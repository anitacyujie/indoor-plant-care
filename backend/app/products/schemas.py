"""Products as the API accepts and returns them."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, PlainSerializer, model_validator

from app.core.schemas import Days, NonEmptyStr, StrictModel, decimal_to_json_number


# Decimal, not float, so values stay exactly as printed (0.2 stays 0.2) and
# later math on them has no binary rounding error. In JSON it is a number:
# with at most 2 decimal places up to 100, float shows each value exactly.
Percent = Annotated[
    Decimal,
    Field(ge=0, le=100, decimal_places=2),
    PlainSerializer(decimal_to_json_number, when_used="json"),
]

# How P and K are printed. The US and Canada use oxides (P2O5, K2O); the EU
# defaults to oxides but allows elements; Australia uses elements (P, K).
NpkBasis = Literal["oxide", "elemental"]


class Npk(StrictModel):
    """NPK as printed on the label, in percent, e.g. 9-3-6.

    Each number is a percent of the product, but P and K may be oxide
    equivalents, so the three do not add up to a share of the product and
    their total is not checked.
    """

    n: Percent
    p: Percent
    k: Percent
    basis: NpkBasis  # no default: a wrong guess would silently mislabel the data


class IntervalFrequency(StrictModel):
    kind: Literal["interval"]
    days: Days


class EveryWateringFrequency(StrictModel):
    kind: Literal["every_watering"]


class AsNeededFrequency(StrictModel):
    """No fixed schedule, e.g. a leaf spray for deficient plants."""

    kind: Literal["as_needed"]


# "kind" decides which model validates the rest, like a sealed interface.
LabelFrequency = Annotated[
    IntervalFrequency | EveryWateringFrequency | AsNeededFrequency,
    Field(discriminator="kind"),
]

PositiveAmount = Annotated[float, Field(gt=0)]

# How a direction is applied: watering plants in soil, feeding a hydroponic
# (or semi-hydro) reservoir, or spraying the leaves. A care plan picks the
# directions that fit its group's growing medium by this field.
Application = Literal["soil", "hydroponic", "foliar"]

# Units as printed on the label; nothing is converted when stored. Volume
# units are US customary (a US quart, not an imperial one). pump and drop
# have no fixed size, so code cannot convert them without the user measuring.
AmountUnit = Literal["ml", "g", "tsp", "tbsp", "fl_oz", "cup", "pump", "drop"]
WaterUnit = Literal["L", "gal", "qt", "pt", "cup", "fl_oz"]


class LabelDirection(StrictModel):
    """One dose and how often to apply it, in the units printed on the label.

    Labels often give several, e.g. 1/4 tsp per gallon every watering, or
    1 tsp per gallon monthly, so dose and frequency are kept together.
    """

    application: Application
    amount: PositiveAmount
    amount_unit: AmountUnit
    water_volume: PositiveAmount
    water_unit: WaterUnit
    frequency: LabelFrequency
    # What this direction is for, as printed, e.g. "maintenance".
    use: NonEmptyStr | None = None
    # Conditions the fields above cannot hold, e.g. "first 2-3 waterings only"
    # or "rinse leaves with fresh water the next day". For the user to read.
    details: str = ""

    @model_validator(mode="after")
    def check_foliar_is_not_every_watering(self) -> Self:
        # A leaf spray is not part of watering.
        if self.application == "foliar" and self.frequency.kind == "every_watering":
            raise ValueError("a foliar direction cannot be every watering")
        return self


def check_direction_uses(directions: list[LabelDirection]) -> None:
    """With several directions for one application, each needs a distinct use.

    Directions for different applications are told apart by the
    application, so one soil and one hydroponic direction need no use.
    """
    uses_by_application: dict[str, list[str | None]] = {}
    for direction in directions:
        uses_by_application.setdefault(direction.application, []).append(direction.use)
    for application, uses in uses_by_application.items():
        if len(uses) < 2:
            continue
        names = set()
        for use in uses:
            if use is None:
                raise ValueError(
                    f"each {application} direction needs a use when there are several"
                )
            names.add(use.casefold())
        if len(names) != len(uses):
            raise ValueError(f"{application} direction uses must be unique")


# What the product is for in care, and its material form. Slow-release is
# how nutrients are released, not a form. Only a migrated supplement can have
# an unknown form (None); the API always writes one.
ProductRole = Literal["fertilizer", "supplement"]
PhysicalForm = Literal["liquid", "soluble_powder", "granules"]


class ProductFields(StrictModel):
    """A care product as the grower registers it.

    Brand, name, role and form are enough; NPK and label directions can be
    added later, but whatever is supplied is checked in full.
    """

    brand: NonEmptyStr
    name: NonEmptyStr
    role: ProductRole
    physical_form: PhysicalForm
    npk: Npk | None = None
    label_directions: list[LabelDirection] = Field(default_factory=list)
    notes: str = ""

    @model_validator(mode="after")
    def check_product_rules(self) -> Self:
        check_direction_uses(self.label_directions)
        return self


class ProductCreate(ProductFields):
    """POST /products: NPK and directions may be left out (none and [])."""


class ProductReplace(ProductFields):
    """PUT /products/{id} replaces everything, so NPK and directions must be
    stated (null and [] are fine): a client that leaves one out gets 422
    instead of silently clearing the label data."""

    npk: Npk | None
    label_directions: list[LabelDirection]


class FormulationRead(StrictModel):
    """One composition of a product, with the label directions printed for it."""

    id: int
    npk: Npk | None
    label_directions: list[LabelDirection]


class ProductRead(StrictModel):
    """A saved product, as the API returns it.

    Role and form are on the product; NPK and directions are under its
    formulations, oldest first. physical_form is None only for a migrated
    supplement.
    """

    id: int
    brand: str
    name: str
    role: ProductRole
    physical_form: PhysicalForm | None
    notes: str
    created_at: datetime
    formulations: list[FormulationRead]

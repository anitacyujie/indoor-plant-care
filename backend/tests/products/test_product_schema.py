from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from app.products.schemas import (
    AsNeededFrequency,
    EveryWateringFrequency,
    IntervalFrequency,
    LabelFrequency,
    Npk,
    ProductCreate,
)


def set_field(data, path, value):
    """Set a nested value, e.g. path ("npk", "n") sets data["npk"]["n"]."""
    *parents, last = path
    for key in parents:
        data = data[key]
    data[last] = value


def rejects(data):
    with pytest.raises(ValidationError):
        ProductCreate.model_validate(data)


VALID_NPK = {"n": 9, "p": 3, "k": 6, "basis": "oxide"}


# --- ProductCreate: the whole product


def test_valid_product_passes(product):
    result = ProductCreate.model_validate(product)
    assert result.npk.n == Decimal("9")
    assert isinstance(result.label_directions[0].frequency, EveryWateringFrequency)
    assert isinstance(result.label_directions[1].frequency, IntervalFrequency)


@pytest.mark.parametrize("blank", ["", "   "])
@pytest.mark.parametrize("field", ["brand", "name"])
def test_required_text_rejects_blank(product, field, blank):
    product[field] = blank
    rejects(product)


def test_text_is_stripped(product):
    product["brand"] = "  Dyna-Gro  "
    assert ProductCreate.model_validate(product).brand == "Dyna-Gro"


# PRD-01: the four fields a new product needs.
@pytest.mark.parametrize("field", ["brand", "name", "role", "physical_form"])
def test_required_field_missing_rejected(product, field):
    del product[field]
    rejects(product)


def test_notes_default_to_empty(product):
    del product["notes"]
    assert ProductCreate.model_validate(product).notes == ""


# Only migrated records lack a form; the API never writes one without it.
def test_physical_form_cannot_be_null(product):
    rejects(product | {"physical_form": None})


# --- role and physical form (PRD-03): independent, matched exactly like enums


@pytest.mark.parametrize("role", ["fertilizer", "supplement"])
def test_role_accepts_each_value(product, role):
    assert ProductCreate.model_validate(product | {"role": role}).role == role


@pytest.mark.parametrize("role", ["additive", "Fertilizer"])
def test_unknown_role_rejected(product, role):
    rejects(product | {"role": role})


@pytest.mark.parametrize("form", ["liquid", "soluble_powder", "granules"])
def test_form_accepts_each_value(product, form):
    assert ProductCreate.model_validate(product | {"physical_form": form}).physical_form == form


@pytest.mark.parametrize("form", ["slow_release", "Liquid"])
def test_unknown_form_rejected(product, form):
    rejects(product | {"physical_form": form})


# The combined type is gone from the write shape; a client still sending it
# gets an error instead of having it ignored.
def test_type_field_rejected(product):
    rejects(product | {"type": "liquid_fertilizer"})


# --- npk is optional for both roles (PRD-10)


@pytest.mark.parametrize("role", ["fertilizer", "supplement"])
@pytest.mark.parametrize(
    "npk, accepted",
    [
        (None, True),
        (VALID_NPK, True),
        ({"n": 9, "p": 3, "basis": "oxide"}, False),
        ({"n": 9, "p": 3, "k": 6}, False),
    ],
    ids=["absent", "complete", "partial-no-k", "partial-no-basis"],
)
def test_npk_optional_for_each_role(product, role, npk, accepted):
    product["role"] = role
    if npk is None:
        del product["npk"]
    else:
        product["npk"] = npk
    if accepted:
        assert ProductCreate.model_validate(product).npk == (npk and Npk.model_validate(npk))
    else:
        rejects(product)


# --- Npk: validated on its own, so no product-level rule can reject it instead


NUTRIENTS = ["n", "p", "k"]


@pytest.mark.parametrize("value", [0, 100])
@pytest.mark.parametrize("nutrient", NUTRIENTS)
def test_npk_accepts_range_boundaries(nutrient, value):
    Npk.model_validate(VALID_NPK | {nutrient: value})


@pytest.mark.parametrize("value", [-0.01, 100.01])
@pytest.mark.parametrize("nutrient", NUTRIENTS)
def test_npk_rejects_out_of_range(nutrient, value):
    with pytest.raises(ValidationError):
        Npk.model_validate(VALID_NPK | {nutrient: value})


def test_npk_accepts_two_decimal_places():
    Npk.model_validate(VALID_NPK | {"n": 0.25})


def test_npk_rejects_three_decimal_places():
    with pytest.raises(ValidationError):
        Npk.model_validate(VALID_NPK | {"n": 0.125})


def test_npk_rejects_non_number():
    with pytest.raises(ValidationError):
        Npk.model_validate(VALID_NPK | {"n": "nine"})


# Regression: with float, these values lose exactness (0.2 + 83.9 + 15.9 is
# slightly above 100). Decimal keeps each value exactly as printed.
def test_npk_keeps_values_exact():
    npk = Npk.model_validate(VALID_NPK | {"n": 0.2, "p": 83.9, "k": 15.9})
    assert (npk.n, npk.p, npk.k) == (Decimal("0.2"), Decimal("83.9"), Decimal("15.9"))
    assert npk.n + npk.p + npk.k == 100


# P and K may be oxide equivalents, so the total is deliberately not checked.
def test_npk_total_over_100_accepted():
    Npk.model_validate(VALID_NPK | {"n": 82, "p": 30, "k": 10})


@pytest.mark.parametrize("basis", ["oxide", "elemental"])
def test_npk_accepts_each_basis(basis):
    assert Npk.model_validate(VALID_NPK | {"basis": basis}).basis == basis


def test_npk_basis_is_required():
    data = dict(VALID_NPK)
    del data["basis"]
    with pytest.raises(ValidationError):
        Npk.model_validate(data)


def test_npk_rejects_unknown_basis():
    with pytest.raises(ValidationError):
        Npk.model_validate(VALID_NPK | {"basis": "metric"})


# --- LabelDirection


# PRD-20: directions are optional; supplied ones are still checked below.
@pytest.mark.parametrize("omit", [True, False], ids=["omitted", "empty"])
def test_label_directions_optional(product, omit):
    if omit:
        del product["label_directions"]
    else:
        product["label_directions"] = []
    assert ProductCreate.model_validate(product).label_directions == []


@pytest.mark.parametrize("bad", [0, -1])
@pytest.mark.parametrize("field", ["amount", "water_volume"])
def test_amount_must_be_positive(product, field, bad):
    product["label_directions"][0][field] = bad
    rejects(product)


@pytest.mark.parametrize("field", ["amount", "water_volume"])
def test_small_positive_amount_accepted(product, field):
    product["label_directions"][0][field] = 0.01
    ProductCreate.model_validate(product)


@pytest.mark.parametrize("unit", ["ml", "g", "tsp", "tbsp", "fl_oz", "cup", "pump", "drop"])
def test_amount_unit_accepts_each_unit(product, unit):
    product["label_directions"][0]["amount_unit"] = unit
    ProductCreate.model_validate(product)


@pytest.mark.parametrize("unit", ["L", "gal", "qt", "pt", "cup", "fl_oz"])
def test_water_unit_accepts_each_unit(product, unit):
    product["label_directions"][0]["water_unit"] = unit
    ProductCreate.model_validate(product)


# capful: no fixed size and not added yet; ml: a dose unit, not a water volume;
# "fl oz": the id is fl_oz, so the printed spelling is not accepted.
@pytest.mark.parametrize(
    "field, bad_unit",
    [("amount_unit", "capful"), ("amount_unit", "fl oz"), ("water_unit", "ml"), ("water_unit", "pump")],
)
def test_unknown_unit_rejected(product, field, bad_unit):
    product["label_directions"][0][field] = bad_unit
    rejects(product)


# --- application: how a direction is applied


# Direction 1 is monthly, so foliar is allowed there too.
@pytest.mark.parametrize("application", ["soil", "hydroponic", "foliar"])
def test_application_accepts_each_value(product, application):
    product["label_directions"][1]["application"] = application
    result = ProductCreate.model_validate(product)
    assert result.label_directions[1].application == application


@pytest.mark.parametrize("bad", ["Soil", "drench", None])
def test_unknown_application_rejected(product, bad):
    product["label_directions"][0]["application"] = bad
    rejects(product)


def test_application_is_required(product):
    del product["label_directions"][0]["application"]
    rejects(product)


def test_foliar_every_watering_rejected(product):
    assert product["label_directions"][0]["frequency"] == {"kind": "every_watering"}
    product["label_directions"][0]["application"] = "foliar"
    rejects(product)


def test_foliar_as_needed_accepted(product):
    product["label_directions"][0] |= {"application": "foliar", "frequency": {"kind": "as_needed"}}
    ProductCreate.model_validate(product)


# --- LabelFrequency: "kind" picks the model


frequency = TypeAdapter(LabelFrequency)


def test_interval_accepts_one_day():
    assert frequency.validate_python({"kind": "interval", "days": 1}).days == 1


@pytest.mark.parametrize("bad_days", [0, -1, 1.5])
def test_interval_rejects_bad_days(bad_days):
    with pytest.raises(ValidationError):
        frequency.validate_python({"kind": "interval", "days": bad_days})


def test_interval_requires_days():
    with pytest.raises(ValidationError):
        frequency.validate_python({"kind": "interval"})


def test_every_watering_rejects_days():
    with pytest.raises(ValidationError):
        frequency.validate_python({"kind": "every_watering", "days": 7})


def test_as_needed_accepted():
    assert isinstance(frequency.validate_python({"kind": "as_needed"}), AsNeededFrequency)


def test_as_needed_rejects_days():
    with pytest.raises(ValidationError):
        frequency.validate_python({"kind": "as_needed", "days": 7})


@pytest.mark.parametrize("bad_kind", ["monthly", "Interval", None])
def test_unknown_kind_rejected(bad_kind):
    with pytest.raises(ValidationError):
        frequency.validate_python({"kind": bad_kind, "days": 7})


def test_kind_is_required():
    with pytest.raises(ValidationError):
        frequency.validate_python({"days": 7})


# --- use: needed to tell several directions for one application apart


def test_single_direction_needs_no_use(product):
    product["label_directions"] = product["label_directions"][:1]
    del product["label_directions"][0]["use"]
    assert ProductCreate.model_validate(product).label_directions[0].use is None


def test_several_directions_each_need_a_use(product):
    del product["label_directions"][1]["use"]
    rejects(product)


def test_one_direction_per_application_needs_no_use(product):
    for direction in product["label_directions"]:
        del direction["use"]
    product["label_directions"][1]["application"] = "hydroponic"
    ProductCreate.model_validate(product)


def test_same_use_in_different_applications_accepted(product):
    product["label_directions"][1] |= {"application": "hydroponic", "use": "maintenance"}
    ProductCreate.model_validate(product)


# The two soil directions break the rule; a single hydroponic direction
# checked before them does not end the check early.
def test_unnamed_soil_direction_rejected_beside_other_application(product):
    del product["label_directions"][1]["use"]
    hydroponic = dict(product["label_directions"][0], application="hydroponic")
    product["label_directions"].insert(0, hydroponic)
    rejects(product)


@pytest.mark.parametrize(
    "first, second",
    [
        ("maintenance", "maintenance"),
        ("Maintenance", "maintenance"),
        ("maintenance ", "maintenance"),
    ],
    ids=["same", "different-case", "extra-space"],
)
def test_several_directions_reject_duplicate_use(product, first, second):
    product["label_directions"][0]["use"] = first
    product["label_directions"][1]["use"] = second
    rejects(product)


def test_details_default_to_empty(product):
    del product["label_directions"][0]["details"]
    assert ProductCreate.model_validate(product).label_directions[0].details == ""


@pytest.mark.parametrize("blank", ["", "   "])
def test_use_rejects_blank(product, blank):
    product["label_directions"] = product["label_directions"][:1]
    product["label_directions"][0]["use"] = blank
    rejects(product)


# --- unknown fields are rejected at every level


@pytest.mark.parametrize(
    "path",
    [
        ("unknown_field",),
        ("npk", "unknown_field"),
        ("label_directions", 0, "note"),  # the old name of "use"
        ("label_directions", 1, "frequency", "unknown_field"),
    ],
    ids=["top-level", "npk", "direction-old-note", "frequency"],
)
def test_unknown_field_rejected(product, path):
    set_field(product, path, "typo or stale field")
    rejects(product)


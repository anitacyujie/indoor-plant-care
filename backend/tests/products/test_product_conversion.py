"""Conversion between the API shape (ProductCreate / ProductRead) and the tables."""

import json
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.products.models import Product, ProductFormulation, ProductLabelDirection
from app.products.router import fill_product, product_to_read
from app.products.schemas import AsNeededFrequency, ProductCreate


def save_and_reload(session, data: dict) -> Product:
    product = fill_product(Product(), ProductCreate.model_validate(data))
    session.add(product)
    session.commit()
    session.expire_all()  # force a fresh read from the database
    return product


def without_saved_fields(read) -> dict:
    """The read shape without what the database assigns (IDs and created_at)."""
    return read.model_dump(exclude={"id": True, "created_at": True, "formulations": {"__all__": {"id"}}})


def as_read(data: dict, role: str, physical_form: str | None) -> dict:
    """data as it reads back: role and form on the product, NPK and directions
    under its one formulation."""
    written = ProductCreate.model_validate(data).model_dump()
    return {
        "brand": written["brand"],
        "name": written["name"],
        "role": role,
        "physical_form": physical_form,
        "notes": written["notes"],
        "formulations": [{"npk": written["npk"], "label_directions": written["label_directions"]}],
    }


# --- round trip: what goes in comes back out


def test_full_product_round_trips(session, product):
    read = product_to_read(save_and_reload(session, product))
    assert without_saved_fields(read) == as_read(product, "fertilizer", "liquid")


def test_additive_without_npk_round_trips(session, product):
    product["type"] = "additive"
    del product["npk"]
    read = product_to_read(save_and_reload(session, product))
    assert read.formulations[0].npk is None
    assert without_saved_fields(read) == as_read(product, "supplement", None)


def test_read_includes_id_and_created_at(session, product):
    read = product_to_read(save_and_reload(session, product))
    assert read.id == 1
    assert isinstance(read.created_at, datetime)


# --- how the nested API shape maps to flat columns


def test_npk_maps_to_four_columns(session, product):
    product["npk"] = {"n": 0.25, "p": 3, "k": 15.9, "basis": "elemental"}
    saved = save_and_reload(session, product)
    formulation = saved.formulations[0]
    columns = (formulation.npk_n, formulation.npk_p, formulation.npk_k, formulation.npk_basis)
    assert columns == (Decimal("0.25"), Decimal("3"), Decimal("15.9"), "elemental")


def test_frequency_maps_to_kind_and_days(session, product):
    saved = save_and_reload(session, product)
    columns = [(d.frequency_kind, d.frequency_days) for d in saved.formulations[0].label_directions]
    assert columns == [("every_watering", None), ("interval", 30)]


def test_as_needed_maps_to_kind_without_days(session, product):
    product["label_directions"][1]["frequency"] = {"kind": "as_needed"}
    saved = save_and_reload(session, product)
    assert (saved.formulations[0].label_directions[1].frequency_kind, saved.formulations[0].label_directions[1].frequency_days) == ("as_needed", None)
    assert product_to_read(saved).formulations[0].label_directions[1].frequency == AsNeededFrequency(kind="as_needed")


def test_details_map_to_their_column(session, product):
    product["label_directions"][1]["details"] = "First 2-3 waterings only."
    saved = save_and_reload(session, product)
    assert [d.details for d in saved.formulations[0].label_directions] == ["", "First 2-3 waterings only."]
    assert product_to_read(saved).formulations[0].label_directions[1].details == "First 2-3 waterings only."


def test_application_maps_to_its_column(session, product):
    product["label_directions"][1]["application"] = "foliar"
    saved = save_and_reload(session, product)
    assert [d.application for d in saved.formulations[0].label_directions] == ["soil", "foliar"]
    assert [d.application for d in product_to_read(saved).formulations[0].label_directions] == ["soil", "foliar"]


def test_directions_keep_their_order(session, product):
    third = dict(product["label_directions"][0], use="third")
    product["label_directions"].append(third)
    saved = save_and_reload(session, product)
    assert [d.position for d in saved.formulations[0].label_directions] == [0, 1, 2]
    assert [d.use for d in product_to_read(saved).formulations[0].label_directions] == [
        "maintenance",
        "monthly feeding",
        "third",
    ]


# --- update: filling an existing product replaces it


def test_fill_existing_product_replaces_fields_and_directions(session, product):
    saved = save_and_reload(session, product)
    product["name"] = "Grow"
    product["label_directions"] = product["label_directions"][:1]

    fill_product(saved, ProductCreate.model_validate(product))
    session.commit()
    session.expire_all()

    assert saved.name == "Grow"
    assert [d.use for d in saved.formulations[0].label_directions] == ["maintenance"]
    # Old rows are deleted, not left behind without a product.
    assert session.scalar(select(func.count()).select_from(ProductLabelDirection)) == 1


def test_fill_existing_product_with_same_directions(session, product):
    saved = save_and_reload(session, product)
    fill_product(saved, ProductCreate.model_validate(product))
    session.commit()
    assert len(saved.formulations[0].label_directions) == 2


# Updating rows in place would also collide here: row 0 takes "b" while row 1
# still has it.
def test_fill_existing_product_with_swapped_uses(session, product):
    saved = save_and_reload(session, product)
    first, second = product["label_directions"]
    first["use"], second["use"] = second["use"], first["use"]

    fill_product(saved, ProductCreate.model_validate(product))
    session.commit()
    session.expire_all()

    assert [d.use for d in saved.formulations[0].label_directions] == ["monthly feeding", "maintenance"]


def test_fill_existing_product_can_remove_npk(session, product):
    saved = save_and_reload(session, product)
    product["type"] = "additive"
    del product["npk"]

    fill_product(saved, ProductCreate.model_validate(product))
    session.commit()

    formulation = saved.formulations[0]
    npk = (formulation.npk_n, formulation.npk_p, formulation.npk_k, formulation.npk_basis)
    assert npk == (None, None, None, None)


# --- JSON output


def test_npk_is_a_json_number(session, product):
    product["npk"] = {"n": 9, "p": 0.25, "k": 15.9, "basis": "oxide"}
    read = product_to_read(save_and_reload(session, product))
    npk = json.loads(read.model_dump_json())["formulations"][0]["npk"]
    assert npk == {"n": 9, "p": 0.25, "k": 15.9, "basis": "oxide"}
    assert isinstance(npk["n"], int)  # whole numbers print as 9, not 9.0


# --- role, form and formulations in the read shape (PRD-03, PRD-42)


@pytest.mark.parametrize(
    "type, role, form",
    [
        ("liquid_fertilizer", "fertilizer", "liquid"),
        ("soluble_powder", "fertilizer", "soluble_powder"),
        ("additive", "supplement", None),
    ],
)
def test_type_maps_to_role_and_form(session, product, type, role, form):
    product["type"] = type
    body = json.loads(product_to_read(save_and_reload(session, product)).model_dump_json())
    assert (body["role"], body["physical_form"]) == (role, form)
    # type, NPK and directions now live elsewhere: role and form on the
    # product, NPK and directions under its formulation.
    assert not {"type", "npk", "label_directions"} & body.keys()
    [formulation] = body["formulations"]
    assert formulation["npk"] == {"n": 9, "p": 3, "k": 6, "basis": "oxide"}
    assert [d["use"] for d in formulation["label_directions"]] == ["maintenance", "monthly feeding"]


def test_read_lists_formulations_in_id_order(session, product):
    saved = save_and_reload(session, product)
    first_id = saved.formulations[0].id
    saved.formulations.append(ProductFormulation(npk_n=Decimal("7"), npk_p=Decimal("9"), npk_k=Decimal("5"), npk_basis="elemental"))
    session.commit()
    session.expire_all()

    read = product_to_read(saved)
    assert [f.id for f in read.formulations] == [first_id, first_id + 1]
    assert [f.npk.n for f in read.formulations] == [Decimal("9"), Decimal("7")]
    assert [len(f.label_directions) for f in read.formulations] == [2, 0]

"""Database constraints on the products table (Pydantic checks the same rules at the API)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.products.models import Product


def make_product(**fields):
    return Product(
        **({"brand": "Dyna-Gro", "name": "Foliage-Pro", "role": "fertilizer", "physical_form": "liquid"} | fields)
    )


def save(session, product):
    session.add(product)
    session.commit()
    return product


def rejected(session, product, constraint):
    session.add(product)
    with pytest.raises(IntegrityError, match=constraint):
        session.commit()


def test_valid_product_round_trips(session):
    before = datetime.now(UTC)
    product = save(session, make_product())
    session.expire_all()  # force a fresh read from the database
    assert product.id == 1
    assert (product.role, product.physical_form) == ("fertilizer", "liquid")
    assert product.notes == ""
    assert before <= product.created_at <= datetime.now(UTC)


@pytest.mark.parametrize("missing", ["brand", "name", "role"])
def test_required_column(session, missing):
    product = make_product()
    setattr(product, missing, None)
    rejected(session, product, f"NOT NULL.*{missing}")


@pytest.mark.parametrize("field", ["brand", "name"])
@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_text_rejected(session, field, blank):
    rejected(session, make_product(**{field: blank}), f"{field}_not_blank")


# --- role and physical form (PRD-03)


@pytest.mark.parametrize("role", ["fertilizer", "supplement"])
def test_role_accepts_each_value(session, role):
    save(session, make_product(role=role))


def test_unknown_role_rejected(session):
    rejected(session, make_product(role="additive"), "valid_role")


@pytest.mark.parametrize("form", ["liquid", "soluble_powder", "granules", None])
def test_form_accepts_each_value_and_null(session, form):
    product = save(session, make_product(physical_form=form))
    session.expire_all()
    assert product.physical_form == form


@pytest.mark.parametrize("form", ["slow_release", "Liquid"])
def test_unknown_form_rejected(session, form):
    rejected(session, make_product(physical_form=form), "valid_physical_form")


# --- identity: brand + name + form (PRD-06, ADR 0006)


@pytest.mark.parametrize(
    "brand, name",
    [("Dyna-Gro", "Foliage-Pro"), ("dyna-gro", "FOLIAGE-PRO")],
    ids=["same", "different-case"],
)
def test_duplicate_brand_name_and_form_rejected(session, brand, name):
    save(session, make_product())
    rejected(session, make_product(brand=brand, name=name), "UNIQUE")


@pytest.mark.parametrize(
    "fields", [{"name": "Grow"}, {"brand": "Other"}], ids=["same-brand", "same-name"]
)
def test_same_brand_or_name_alone_accepted(session, fields):
    save(session, make_product())
    save(session, make_product(**fields))


def test_same_brand_and_name_in_two_forms_accepted(session):
    save(session, make_product(physical_form="liquid"))
    save(session, make_product(physical_form="soluble_powder"))


def test_two_unknown_forms_rejected(session):
    save(session, make_product(role="supplement", physical_form=None))
    rejected(session, make_product(role="supplement", physical_form=None), "UNIQUE")


# Characterization: an unknown form conflicting with a known one spans rows,
# so the API checks it (like PRD-32); a direct write can store both.
def test_unknown_and_known_form_accepted_in_database(session):
    save(session, make_product(role="supplement", physical_form=None))
    save(session, make_product(physical_form="liquid"))

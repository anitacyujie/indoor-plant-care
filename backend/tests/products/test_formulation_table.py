"""Database constraints on product_formulations (Pydantic checks the NPK rules at the API)."""

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.products.models import Product, ProductFormulation

NPK = {"npk_n": Decimal("9"), "npk_p": Decimal("3"), "npk_k": Decimal("6"), "npk_basis": "oxide"}


@pytest.fixture
def product(session):
    product = Product(brand="Dyna-Gro", name="Foliage-Pro", role="fertilizer", physical_form="liquid")
    session.add(product)
    session.commit()
    return product


def make_formulation(product, **fields):
    return ProductFormulation(**({"product_id": product.id} | NPK | fields))


def save(session, formulation):
    session.add(formulation)
    session.commit()
    return formulation


def rejected(session, formulation, constraint):
    session.add(formulation)
    with pytest.raises(IntegrityError, match=constraint):
        session.commit()


def test_valid_formulation_round_trips(session, product):
    formulation = save(session, make_formulation(product, npk_n=Decimal("0.25")))
    session.expire_all()  # force a fresh read from the database
    assert (formulation.npk_n, formulation.npk_p, formulation.npk_k) == (Decimal("0.25"), Decimal("3"), Decimal("6"))
    assert [f.id for f in product.formulations] == [formulation.id]


def test_unknown_basis_rejected(session, product):
    rejected(session, make_formulation(product, npk_basis="metric"), "valid_npk_basis")


@pytest.mark.parametrize("missing", ["npk_n", "npk_p", "npk_k", "npk_basis"])
def test_npk_is_all_or_none(session, product, missing):
    rejected(session, make_formulation(product, **{missing: None}), "npk_all_or_none")


@pytest.mark.parametrize("nutrient", ["npk_n", "npk_p", "npk_k"])
@pytest.mark.parametrize("value", ["-0.01", "100.01"])
def test_npk_out_of_range_rejected(session, product, nutrient, value):
    rejected(session, make_formulation(product, **{nutrient: Decimal(value)}), "npk_in_range")


@pytest.mark.parametrize("value", ["0", "100"])
def test_npk_range_boundaries_accepted(session, product, value):
    save(session, make_formulation(product, npk_n=Decimal(value), npk_p=Decimal(value), npk_k=Decimal(value)))


def test_formulation_without_npk_accepted(session, product):
    formulation = save(session, make_formulation(product, **dict.fromkeys(NPK)))
    assert formulation.npk_basis is None


def test_unknown_product_rejected(session):
    session.add(ProductFormulation(product_id=999))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.commit()


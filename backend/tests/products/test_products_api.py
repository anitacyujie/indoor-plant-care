"""API tests for creating and reading products."""

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.products.models import Product, ProductFormulation, ProductLabelDirection


def create(client, product):
    return client.post("/products", json=product)


def without_saved_fields(body: dict) -> dict:
    """body without what the server assigns: product and formulation IDs and created_at."""
    kept = {key: value for key, value in body.items() if key not in ("id", "created_at")}
    kept["formulations"] = [
        {key: value for key, value in f.items() if key != "id"} for f in kept["formulations"]
    ]
    return kept


def as_read(written: dict, role: str = "fertilizer", physical_form: str | None = "liquid") -> dict:
    """How a written product reads back, without saved fields: role and form on
    the product, NPK and directions under its one formulation."""
    return {
        "brand": written["brand"],
        "name": written["name"],
        "role": role,
        "physical_form": physical_form,
        "notes": written["notes"],
        "formulations": [
            {"npk": written.get("npk"), "label_directions": written["label_directions"]}
        ],
    }


# --- POST /products


def test_create_returns_201_with_saved_product(client, product):
    response = create(client, product)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert "created_at" in body
    # NPK comes back as numbers: 9, not "9".
    assert without_saved_fields(body) == {
        "brand": "Dyna-Gro",
        "name": "Foliage-Pro",
        "role": "fertilizer",
        "physical_form": "liquid",
        "notes": "Urea-free.",
        "formulations": [
            {
                "npk": {"n": 9, "p": 3, "k": 6, "basis": "oxide"},
                "label_directions": product["label_directions"],
            }
        ],
    }
    assert isinstance(body["formulations"][0]["id"], int)


def test_created_product_can_be_read_back(client, product):
    created = create(client, product).json()
    response = client.get(f"/products/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_invalid_product_returns_422_and_saves_nothing(client, product):
    del product["npk"]["k"]  # partial NPK
    response = create(client, product)
    assert response.status_code == 422
    assert client.get("/products").json() == []


@pytest.mark.parametrize(
    "brand, name",
    [("Dyna-Gro", "Foliage-Pro"), ("DYNA-GRO", "foliage-pro")],
    ids=["same", "different-case"],
)
def test_duplicate_brand_and_name_returns_409(client, product, brand, name):
    create(client, product)
    response = create(client, product | {"brand": brand, "name": name})
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]
    assert len(client.get("/products").json()) == 1


def insert_legacy(engine, brand="Dyna-Gro", name="Foliage-Pro") -> int:
    """A migrated supplement without form, which the API can no longer write."""
    with Session(engine) as session:
        legacy = Product(brand=brand, name=name, role="supplement", physical_form=None)
        legacy.formulations = [ProductFormulation()]
        session.add(legacy)
        session.commit()
        return legacy.id


# PRD-06: an unknown form (a migrated additive) conflicts with any form of the
# same brand and name, so the grower fills in the form instead of adding a
# likely duplicate.
def test_unknown_form_conflicts_with_known_form(client, product, isolated_engine):
    insert_legacy(isolated_engine)
    before = client.get("/products").json()
    response = create(client, product | {"brand": "DYNA-GRO", "name": "foliage-pro"})
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]
    assert client.get("/products").json() == before


def test_same_brand_and_name_in_two_forms_created(client, product):
    liquid = create(client, product | {"physical_form": "liquid"})
    powder = create(client, product | {"physical_form": "soluble_powder"})
    assert (liquid.status_code, powder.status_code) == (201, 201)
    forms = [p["physical_form"] for p in client.get("/products").json()]
    assert sorted(forms) == ["liquid", "soluble_powder"]


def test_create_works_after_a_conflict(client, product):
    create(client, product)
    create(client, product)  # 409; its failed transaction must not linger
    response = create(client, product | {"name": "Grow"})
    assert response.status_code == 201


# --- GET /products


def test_list_is_empty_at_first(client):
    response = client.get("/products")
    assert response.status_code == 200
    assert response.json() == []


def test_list_is_sorted_by_brand_then_name_ignoring_case(client, product):
    for brand, name in [("b", "x"), ("A", "z"), ("a", "Y"), ("B", "w")]:
        create(client, product | {"brand": brand, "name": name})
    listed = [(p["brand"], p["name"]) for p in client.get("/products").json()]
    assert listed == [("a", "Y"), ("A", "z"), ("B", "w"), ("b", "x")]


# PRD-44: ties on brand and name sort by form id, unknown last. An unknown
# form beside known ones gets past the API only through a direct write.
def test_list_ties_sort_by_form_unknown_last(client, isolated_engine):
    with Session(isolated_engine) as session:
        for brand, name, form in [
            ("Acme", "Grow", "liquid"), ("Acme", "Grow", None),
            ("Acme", "Grow", "granules"), ("acme", "grow", "soluble_powder"),
        ]:
            product = Product(brand=brand, name=name, role="fertilizer", physical_form=form)
            product.formulations = [ProductFormulation()]
            session.add(product)
        session.commit()
    listed = [p["physical_form"] for p in client.get("/products").json()]
    assert listed == ["granules", "liquid", "soluble_powder", None]


def test_list_includes_label_directions(client, product):
    create(client, product)
    listed = client.get("/products").json()
    assert listed[0]["formulations"][0]["label_directions"] == product["label_directions"]


# --- GET /products/{id}


def test_get_unknown_product_returns_404(client):
    response = client.get("/products/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Product 999 not found"


def test_get_with_non_integer_id_returns_422(client):
    assert client.get("/products/abc").status_code == 422



# --- PUT /products/{id}


def replace(client, product_id, product):
    return client.put(f"/products/{product_id}", json=product)


def changed(product: dict) -> dict:
    """product with a new name, NPK, and a single direction."""
    return product | {
        "name": "Grow",
        "npk": {"n": 7, "p": 9, "k": 5, "basis": "elemental"},
        "label_directions": [
            {
                "application": "hydroponic",
                "amount": 5,
                "amount_unit": "ml",
                "water_volume": 1,
                "water_unit": "L",
                "frequency": {"kind": "interval", "days": 14},
                "details": "",
            }
        ],
    }


def test_replace_returns_new_content_with_same_id_and_created_at(client, product):
    created = create(client, product).json()
    response = replace(client, created["id"], changed(product))
    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["created_at"]) == (created["id"], created["created_at"])
    assert without_saved_fields(body) == as_read(
        changed(product) | {"label_directions": [changed(product)["label_directions"][0] | {"use": None}]}
    )


def test_replaced_product_is_read_back(client, product):
    created = create(client, product).json()
    replaced = replace(client, created["id"], changed(product)).json()
    assert client.get(f"/products/{created['id']}").json() == replaced


# Regression: label directions that keep their use and position used to hit
# the unique indexes, since a flush inserts before it deletes.
def test_replace_with_unchanged_content_succeeds(client, product):
    created = create(client, product).json()
    response = replace(client, created["id"], product)
    assert response.status_code == 200
    assert response.json() == created


def test_replace_can_remove_npk(client, product):
    created = create(client, product).json()
    product["npk"] = None
    body = replace(client, created["id"], product).json()
    assert body["formulations"][0]["npk"] is None


def test_replace_unknown_product_returns_404(client, product):
    assert replace(client, 999, product).status_code == 404


def test_replace_with_invalid_body_returns_422_and_keeps_product(client, product):
    created = create(client, product).json()
    response = replace(client, created["id"], product | {"npk": {"n": 9, "p": 3, "basis": "oxide"}})
    assert response.status_code == 422
    assert client.get(f"/products/{created['id']}").json() == created


def test_replace_into_another_products_name_returns_409_and_keeps_product(client, product):
    first = create(client, product).json()
    create(client, product | {"name": "Grow"})
    response = replace(client, first["id"], product | {"name": "GROW"})
    assert response.status_code == 409
    # The old directions were deleted and flushed before the failed commit;
    # the rollback must bring them back.
    assert client.get(f"/products/{first['id']}").json() == first


def test_replace_with_own_name_in_different_case_succeeds(client, product):
    created = create(client, product).json()
    response = replace(client, created["id"], product | {"name": "FOLIAGE-PRO"})
    assert response.status_code == 200
    assert response.json()["name"] == "FOLIAGE-PRO"



# PRD-46: the form can change to fill it in or correct it. Filling in a
# migrated supplement's form keeps its role, and the unknown-form check must
# not count the product itself.
def test_replace_can_fill_in_form(client, product, isolated_engine):
    legacy_id = insert_legacy(isolated_engine)
    response = replace(client, legacy_id, product | {"role": "supplement", "physical_form": "liquid"})
    assert response.status_code == 200
    assert (response.json()["role"], response.json()["physical_form"]) == ("supplement", "liquid")


# Q4: a PUT on a migrated product must supply its form.
def test_replace_legacy_product_requires_form(client, product, isolated_engine):
    legacy_id = insert_legacy(isolated_engine)
    before = client.get(f"/products/{legacy_id}").json()
    del product["physical_form"]
    assert replace(client, legacy_id, product).status_code == 422
    assert client.get(f"/products/{legacy_id}").json() == before


# Either way the target is changed into the liquid Dyna-Gro Foliage-Pro.
@pytest.mark.parametrize("onto", ["same-known-form", "onto-unknown-form"])
def test_replace_into_colliding_form_returns_409_and_keeps_product(client, product, isolated_engine, onto):
    if onto == "same-known-form":
        # Same brand and name: the powder becomes the liquid its namesake is (index).
        other_id = create(client, product).json()["id"]
        target = create(client, product | {"physical_form": "soluble_powder"}).json()
    else:
        # A liquid renamed onto an unknown-form namesake (API check).
        other_id = insert_legacy(isolated_engine)
        target = create(client, product | {"name": "Grow"}).json()
    other = client.get(f"/products/{other_id}").json()
    response = replace(client, target["id"], product)
    assert response.status_code == 409
    assert client.get(f"/products/{target['id']}").json() == target
    assert client.get(f"/products/{other_id}").json() == other


# Q1: PUT keeps the formulation and replaces its NPK and directions in place.
def test_replace_keeps_formulation_id(client, product):
    created = create(client, product).json()
    body = replace(client, created["id"], changed(product)).json()
    [before], [after] = created["formulations"], body["formulations"]
    assert after["id"] == before["id"]
    assert after["npk"] == {"n": 7, "p": 9, "k": 5, "basis": "elemental"}
    assert [d["application"] for d in after["label_directions"]] == ["hydroponic"]


# Q3: editing a product with several formulations waits for T08. Until then
# PUT refuses it instead of rewriting one and dropping the others' directions.
def test_replace_with_several_formulations_returns_409_and_keeps_them(client, product, isolated_engine):
    created = create(client, product).json()
    with Session(isolated_engine) as session:
        second = ProductFormulation(product_id=created["id"])
        second.label_directions = [ProductLabelDirection(
            position=0, application="soil", amount=2, amount_unit="ml", water_volume=1,
            water_unit="L", frequency_kind="as_needed",
        )]
        session.add(second)
        session.commit()
    before = client.get(f"/products/{created['id']}").json()
    assert [len(f["label_directions"]) for f in before["formulations"]] == [2, 1]

    response = replace(client, created["id"], changed(product))
    assert response.status_code == 409
    assert "several formulations" in response.json()["detail"]
    assert client.get(f"/products/{created['id']}").json() == before


# A product without a formulation (only a direct write leaves one) gets its
# initial formulation on PUT, as before the several-formulations refusal.
def test_replace_product_without_formulation_creates_one(client, product, isolated_engine):
    created = create(client, product).json()
    with Session(isolated_engine) as session:
        session.execute(delete(ProductFormulation).where(ProductFormulation.product_id == created["id"]))
        session.commit()

    response = replace(client, created["id"], changed(product))
    assert response.status_code == 200
    [formulation] = response.json()["formulations"]
    assert formulation["npk"] == changed(product)["npk"]


def test_replace_keeps_other_products_directions(client, product):
    first = create(client, product).json()
    second = create(client, product | {"name": "Other"}).json()  # not "Grow", which changed() takes
    assert replace(client, first["id"], changed(product)).status_code == 200
    assert client.get(f"/products/{second['id']}").json() == second

# --- T05: minimal registration (PRD-01, PRD-10, PRD-20, W01)


MALFORMED_DIRECTIONS = [
    {"application": "soil", "amount": 1, "amount_unit": "ml", "water_volume": 1,
     "water_unit": "L", "frequency": {"kind": "as_needed"}, "use": "first"},
    {"application": "soil", "amount": 0, "amount_unit": "ml", "water_volume": 1,
     "water_unit": "L", "frequency": {"kind": "as_needed"}, "use": "second"},
]


# Each role and each form at least once, with only the four required fields.
@pytest.mark.parametrize(
    "role, form",
    [("fertilizer", "granules"), ("supplement", "liquid"), ("supplement", "soluble_powder")],
)
def test_minimal_product_created_for_each_role(client, role, form):
    minimal = {"brand": "Acme", "name": "Grow", "role": role, "physical_form": form}
    response = create(client, minimal)
    assert response.status_code == 201
    read = client.get(f"/products/{response.json()['id']}").json()
    assert without_saved_fields(read) == {
        "brand": "Acme", "name": "Grow", "role": role, "physical_form": form, "notes": "",
        "formulations": [{"npk": None, "label_directions": []}],
    }


# PRD-20: a malformed supplied direction rejects the whole write.
def test_malformed_direction_rejects_whole_write(client, product):
    response = create(client, product | {"label_directions": MALFORMED_DIRECTIONS})
    assert response.status_code == 422
    assert client.get("/products").json() == []

    created = create(client, product).json()
    response = replace(client, created["id"], product | {"label_directions": MALFORMED_DIRECTIONS})
    assert response.status_code == 422
    assert client.get(f"/products/{created['id']}").json() == created


# PRD-48 (Q5): PUT is a full replacement, so it must state NPK and directions;
# a client that leaves one out cannot clear label data by accident.
@pytest.mark.parametrize("field", ["npk", "label_directions"])
def test_replace_requires_npk_and_directions(client, product, field):
    created = create(client, product).json()
    response = replace(client, created["id"], {k: v for k, v in product.items() if k != field})
    assert response.status_code == 422
    assert client.get(f"/products/{created['id']}").json() == created


def test_replace_can_clear_npk_and_directions_explicitly(client, product):
    created = create(client, product).json()
    response = replace(client, created["id"], product | {"npk": None, "label_directions": []})
    assert response.status_code == 200
    [formulation] = response.json()["formulations"]
    assert (formulation["npk"], formulation["label_directions"]) == (None, [])


# W02: register with the minimum, complete the label later, then edit a
# basic detail by sending the stored label data back.
def test_complete_minimal_product_later(client, product):
    other = create(client, product | {"name": "Other"}).json()
    minimal = {"brand": "Acme", "name": "Grow", "role": "fertilizer", "physical_form": "liquid"}
    created = create(client, minimal).json()
    [formulation] = created["formulations"]

    complete = minimal | {"npk": product["npk"], "label_directions": product["label_directions"]}
    response = replace(client, created["id"], complete)
    assert response.status_code == 200
    [completed] = response.json()["formulations"]
    assert completed == {"id": formulation["id"], "npk": product["npk"],
                         "label_directions": product["label_directions"]}
    assert client.get(f"/products/{other['id']}").json() == other

    partial = complete | {"npk": {"n": 9, "p": 3, "basis": "oxide"}}
    assert replace(client, created["id"], partial).status_code == 422
    assert client.get(f"/products/{created['id']}").json()["formulations"] == [completed]

    stored = client.get(f"/products/{created['id']}").json()["formulations"][0]
    basic_edit = minimal | {
        "notes": "Shake well.", "npk": stored["npk"], "label_directions": stored["label_directions"],
    }
    response = replace(client, created["id"], basic_edit)
    assert response.status_code == 200
    assert response.json()["notes"] == "Shake well."
    assert response.json()["formulations"] == [completed]
    assert client.get(f"/products/{other['id']}").json() == other


# --- DELETE /products/{id}


def test_delete_returns_204_and_removes_product(client, product, isolated_engine):
    created = create(client, product).json()
    response = client.delete(f"/products/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/products/{created['id']}").status_code == 404
    # Its formulation and directions went with it.
    with Session(isolated_engine) as session:
        for table in (ProductFormulation, ProductLabelDirection):
            assert session.scalar(select(func.count()).select_from(table)) == 0


def test_delete_keeps_other_products(client, product):
    first = create(client, product).json()
    second = create(client, product | {"name": "Grow"}).json()
    client.delete(f"/products/{first['id']}")
    assert client.get("/products").json() == [second]


def test_delete_unknown_product_returns_404(client):
    assert client.delete("/products/999").status_code == 404

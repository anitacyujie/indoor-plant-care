# Guides

Run either Python example from `backend/` in a fresh interpreter with the [Quick start](../README.md#quick-start) environment. Each uses a temporary in-memory database and a synthetic [owner session](learn.md#owner-session). The examples work offline. Closing the client discards the records.

## Register a [Product](learn.md#product)

Register a supplement with its brand, name, role and form, plus an optional [Label direction](learn.md#label-direction) and its [Label dose](learn.md#label-dose). The [nutrient analysis](learn.md#nutrient-analysis) is optional too and can be added later. Check the [field rules](product.md#1-shape-api).

Save with [`POST /products`](reference.md#post-products), then look up the ID with [`GET /products/{product_id}`](reference.md#get-productsproduct_id).

```python
from tools.local_access import local_owner

data = {
    "brand": "Example",
    "name": "Sample",
    "role": "supplement",
    "physical_form": "liquid",
    "label_directions": [{
        "application": "soil", "amount": 1, "amount_unit": "ml",
        "water_volume": 1, "water_unit": "L",
        "frequency": {"kind": "as_needed"},
    }],
}
with local_owner() as client:
    response = client.post("/products", json=data)
    assert response.status_code == 201, response.text
    item_id = response.json()["id"]
    saved = client.get(f"/products/{item_id}")
    saved.raise_for_status()
    assert saved.json()["name"] == "Sample"
    print(item_id)
```

## Save a [Growing medium](learn.md#growing-medium)

Save a recipe with [`POST /growing-media`](reference.md#post-growing-media) and verify the proportions with [`GET /growing-media/{medium_id}`](reference.md#get-growing-mediamedium_id).

```python
from tools.local_access import local_owner

recipe = {
    "name": "Example mix",
    "method": "soil",
    "components": [
        {"component": "bark", "parts": 2},
        {"component": "perlite", "parts": 1},
    ],
}
with local_owner() as client:
    response = client.post("/growing-media", json=recipe)
    assert response.status_code == 201, response.text
    item_id = response.json()["id"]
    saved = client.get(f"/growing-media/{item_id}")
    saved.raise_for_status()
    parts = {row["component"]: row["parts"] for row in saved.json()["components"]}
    assert parts == {"bark": 2, "perlite": 1}
    print(parts)
```

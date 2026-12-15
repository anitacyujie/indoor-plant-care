# Guides

## Register a [Product](learn.md#product)

Save one synthetic [Product](learn.md#product) and print its ID.

1. Complete the [Quick start](../README.md#quick-start). Use a fresh local database.
2. Use a supplement for this example. For fertilizer, supply the [nutrient analysis](learn.md#nutrient-analysis). Choose a [Label direction](learn.md#label-direction) and copy its [Label dose](learn.md#label-dose). Check the [field rules](product.md#1-shape-api).
3. Run this complete example once. It calls [`POST /products`](reference.md#post-products).

```python
import httpx

data = {
    "brand": "Example",
    "name": "Sample",
    "type": "additive",
    "label_directions": [{
        "application": "soil", "amount": 1, "amount_unit": "ml",
        "water_volume": 1, "water_unit": "L",
        "frequency": {"kind": "as_needed"},
    }],
}
response = httpx.post("http://127.0.0.1:8000/products", json=data)
assert response.status_code == 201, response.text
print(response.json()["id"])
```

## Save a [Growing medium](learn.md#growing-medium)

Save a [Growing medium](learn.md#growing-medium) and print its recipe.

1. Start with the [Quick start](../README.md#quick-start) and an unused recipe name.
2. Choose the ingredients and parts for [`POST /growing-media`](reference.md#post-growing-media).
3. Run the complete example once.

```python
import httpx

recipe = {
    "name": "Example mix",
    "method": "soil",
    "components": [
        {"component": "bark", "parts": 2},
        {"component": "perlite", "parts": 1},
    ],
}
response = httpx.post("http://127.0.0.1:8000/growing-media", json=recipe)
assert response.status_code == 201, response.text
print(response.json()["components"])
```

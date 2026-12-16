# Reference

Signatures list the operation, any parameters (`location:name:type:presence`), request body, success status and result. The request suffix indicates whether the body is required or optional. A dash means no body. Configuration signatures show the default or credential requirement.

## GET /health

```contract
GET /health - 200 object
```

Takes no arguments. Returns an object with `status` set to `ok`. No application errors are defined.

Learn about [health check](learn.md#health-check).

## POST /products

```contract
POST /products ProductCreate:required 201 ProductRead
```

Accepts the [Product fields](product.md#1-shape-api). Returns the saved record with its ID and creation time. A duplicate brand and name returns 409. Invalid fields return 422.

Learn about [product](learn.md#product).

## GET /products

```contract
GET /products - 200 list[ProductRead]
```

Takes no arguments. Returns all records ordered by brand and name, ignoring case. An empty collection returns an empty array. No application errors are defined.

Learn about [product](learn.md#product).

## GET /products/{product_id}

```contract
GET /products/{product_id} path:product_id:integer:required - 200 ProductRead
```

Returns one record with its directions. The integer ID returns 404 if absent and 422 if malformed.

Learn about [product](learn.md#product).

## PUT /products/{product_id}

```contract
PUT /products/{product_id} path:product_id:integer:required ProductCreate:required 200 ProductRead
```

Pass an integer ID and all [Product fields](product.md#1-shape-api). Replaces the directions and returns the updated record with the original ID and timestamp. Errors include 404 for an unknown ID, 409 for a name collision and 422 for invalid input.

Learn about [product](learn.md#product).

## DELETE /products/{product_id}

```contract
DELETE /products/{product_id} path:product_id:integer:required - 204 -
```

Deletes the record and its directions by integer ID. Returns no body. An unknown ID returns 404. Invalid input returns 422.

Learn about [product](learn.md#product).

## POST /products/draft

```contract
POST /products/draft photos[]:required 200 LabelDraftResponse
```

Send one to four files for one label as repeated multipart `photos` fields. Each JPEG, PNG, GIF or WebP file may contain up to 7 MiB. Configure [the API key](#anthropic_api_key) first. Returns extraction, proposed data, problems and call metadata without saving a record. See [draft processing](product.md#5-ai-draft-from-a-label-photo). Oversized files return 413. Unsupported formats return 415. Invalid input, refusal or a product count other than one returns 422. An unusable model response returns 502. Provider unavailability returns 503.

Learn about [label draft](learn.md#label-draft).

## POST /growing-media

```contract
POST /growing-media GrowingMediumCreate:required 201 GrowingMediumRead
```

Send a nonblank `name`, a `method` of `soil`, `semi_hydro` or `hydro`, and optional `notes`. Supply `components` with a [material ID](../backend/app/growing_media/schemas.py) and positive integer `parts`. Use `component` equal to `other` with a `name` for unlisted materials. Only hydro permits an empty mix. Returns the saved recipe. Duplicate names return 409. Invalid or repeated ingredients return 422.

Learn about [growing medium](learn.md#growing-medium).

## GET /growing-media

```contract
GET /growing-media - 200 list[GrowingMediumRead]
```

Takes no arguments. Returns an array ordered by name, ignoring case. No application errors are defined.

Learn about [growing medium](learn.md#growing-medium).

## GET /growing-media/{medium_id}

```contract
GET /growing-media/{medium_id} path:medium_id:integer:required - 200 GrowingMediumRead
```

Returns the recipe for an integer ID. An unknown ID returns 404. Invalid input returns 422.

Learn about [growing medium](learn.md#growing-medium).

## PUT /growing-media/{medium_id}

```contract
PUT /growing-media/{medium_id} path:medium_id:integer:required GrowingMediumCreate:required 200 GrowingMediumRead
```

Pass the integer ID and [complete recipe](#post-growing-media). Returns the replacement including its components. Errors include 404 for an unknown ID, 409 for a name collision and 422 for invalid input.

Learn about [growing medium](learn.md#growing-medium).

## DELETE /growing-media/{medium_id}

```contract
DELETE /growing-media/{medium_id} path:medium_id:integer:required - 204 -
```

Deletes a recipe and its components by integer ID. Returns no body. An unknown ID returns 404. Invalid input returns 422.

Learn about [growing medium](learn.md#growing-medium).

## DATABASE_URL

```contract
DATABASE_URL sqlite:///plant_care.db
```

Optional SQLAlchemy connection URL. The default file lives in the backend directory. An invalid connection can prevent startup or database operations.

Learn about [storage](learn.md#storage).

## ANTHROPIC_API_KEY

```contract
ANTHROPIC_API_KEY required-for-reader
```

Provider secret for live photo requests. Leave it unset for local CRUD. Missing credentials can prevent client initialization. Keep secrets out of version control.

Learn about [label draft](learn.md#label-draft).

## LABEL_MODEL

```contract
LABEL_MODEL claude-opus-5-5
```

Optional provider model ID for photo requests. An unavailable model can cause the request to fail.

Learn about [label draft](learn.md#label-draft).

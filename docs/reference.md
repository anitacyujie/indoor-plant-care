# Reference

Signatures list the operation, any parameters (`location:name:type:presence`), request body, success status and result. The request suffix indicates whether the body is required or optional. A dash means no body. Configuration signatures show the default or credential requirement.

All catalogue and pot operations require a valid `Cf-Access-Jwt-Assertion` header from Cloudflare Access and the [owner session](learn.md#owner-session) cookie. All writes, including sign-in and sign-out, require an `Origin` matching [APP_ORIGIN](#app_origin). A missing or invalid credential can return 401, a disallowed account or origin returns 403 and unavailable access configuration or key retrieval returns 503.

<a name="post-productsdraft"></a>

Photo scanning is disabled. The private application does not mount `POST /products/draft`. See [isolated reader checks](product.md#5-ai-draft-from-a-label-photo).

## GET /health

```contract
GET /health - 200 object
```

Takes no arguments. Returns an object with `status` set to `ok`. No application errors are defined.

Learn about [health check](learn.md#health-check).

## POST /session

```contract
POST /session - 204 -
```

Requires the configured owner's Access assertion and a matching Origin. Sets a Secure, HttpOnly, SameSite=Strict cookie with a fixed 30-day session limit. No public registration.

Learn about the [owner session](learn.md#owner-session).

## POST /logout

```contract
POST /logout - 204 -
```

Revokes the signed-in session and clears its cookie. The browser then goes to `/cdn-cgi/access/logout` to end Access sessions across the organization. To sign back in, obtain a new Access assertion issued more than 30 seconds after logout. An assertion issued during that delay remains ineligible.

Learn about the [owner session](learn.md#owner-session).

## POST /products

```contract
POST /products ProductCreate:required 201 ProductRead
```

Accepts the [Product fields](product.md#1-shape-api); brand, name, role and form are enough. Returns the saved record in the [read shape](product.md#read-shape): role and physical form on the product, NPK and directions under its formulation. The same brand, name and form returns 409, and so does the same brand and name when either form is unknown. Invalid fields return 422.

Learn about [product](learn.md#product).

## GET /products

```contract
GET /products - 200 list[ProductRead]
```

Takes no arguments. Returns all records ordered by brand and name, ignoring case; products sharing both follow by form, unknown last. An empty collection returns an empty array.

Learn about [product](learn.md#product).

## GET /products/{product_id}

```contract
GET /products/{product_id} path:product_id:integer:required - 200 ProductRead
```

Returns one record with its formulations and their directions. The integer ID returns 404 if absent and 422 if malformed.

Learn about [product](learn.md#product).

## PUT /products/{product_id}

```contract
PUT /products/{product_id} path:product_id:integer:required ProductReplace:required 200 ProductRead
```

Pass an integer ID and all [Product fields](product.md#1-shape-api), stating `npk` and `label_directions` even when unchanged. Replaces the fields, NPK and directions, keeping the product and formulation IDs and the timestamp. Errors include 404 for an unknown ID, 409 for a name or form collision or a product with several formulations, and 422 for invalid input.

Learn about [product](learn.md#product).

## DELETE /products/{product_id}

```contract
DELETE /products/{product_id} path:product_id:integer:required - 204 -
```

Deletes the record, its formulations and their directions by integer ID. Returns no body. An unknown ID returns 404. Invalid input returns 422.

Learn about [product](learn.md#product).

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

Takes no arguments. Returns an array ordered by name, ignoring case.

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

## POST /pots

```contract
POST /pots PotsCreate:required 201 list[PotRead]
```

Send a `request_id` (a UUID chosen by the client) and `names`, a list of 1 to 200 pot names. Each name is trimmed and must then have 1 to 30 characters. Names may repeat: every entry creates its own pot with its own ID. If any name is invalid, nothing is created and 422 locates it by list position. Returns the new pots in the order sent, with null care dates. Sending the same `request_id` and names again returns the same pots without creating more. The same `request_id` with different names returns 409.

Learn about [pot](learn.md#pot).

## GET /pots

```contract
GET /pots - 200 list[PotRead]
```

Takes no arguments. Returns every pot in creation order with `last_watered_at`, `last_fed_at` and `last_supplemented_at`. Dates with no effective event are null. Each row includes a care version (initially zero) and the workspace time zone.

Learn about [pot](learn.md#pot).

## POST /pots/{pot_id}/water

```contract
POST /pots/{pot_id}/water path:pot_id:integer:required Water:required 201 EventRead
```

Send a UUID `request_id`, the [pot](learn.md#pot) version as `version` and an offset-aware `occurred_at`. A matching retry returns the original event. Changed content returns 409. A stale new submission returns 409 with the latest row in `detail.current`. Refresh the row before a new tap.

## GET /pots/{pot_id}/history

```contract
GET /pots/{pot_id}/history path:pot_id:integer:required - 200 list[EventRead]
```

Lists effective events for one [pot](learn.md#pot) by descending occurrence then descending event ID. Each entry contains `id`, `operation_id`, `pot_id`, `occurred_at` and `entered_at`. Times use UTC.

## POST /pots/{pot_id}/undo/{operation_id}

```contract
POST /pots/{pot_id}/undo/{operation_id} path:operation_id:string:required path:pot_id:integer:required - 200 PotRead
```

Reverse a standalone watering and return the updated [pot](learn.md#pot). A repeated undo leaves the version unchanged. A missing or mismatched operation returns 404.

## WORKSPACE_TIMEZONE

```contract
WORKSPACE_TIMEZONE America/Los_Angeles
```

Set an IANA time zone for all [pot](learn.md#pot) dates. The phone uses this calendar even when travelling.

## APP_ORIGIN

```contract
APP_ORIGIN unset
```

Exact HTTPS origin of the private application, including the port if nonstandard. Omit paths and the trailing slash.

Learn about the [owner session](learn.md#owner-session).

## ACCESS_ISSUER

```contract
ACCESS_ISSUER unset
```

Trusted Access team URL in the form `https://<team>.cloudflareaccess.com` with no trailing slash. The application uses this issuer's public keys to verify signed assertions.

Learn about the [owner session](learn.md#owner-session).

## ACCESS_AUDIENCE

```contract
ACCESS_AUDIENCE unset
```

Application audience tag from Cloudflare Access. Assertions for another application cannot grant access.

Learn about the [owner session](learn.md#owner-session).

## OWNER_EMAIL

```contract
OWNER_EMAIL unset
```

Exact email address of the single Google account allowed to use this catalogue. Restrict the Access policy to the same account.

Learn about the [owner session](learn.md#owner-session).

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

Leave this provider secret unset. The private application disables scanning even if a key is present.

Learn about [label draft](learn.md#label-draft).

## LABEL_MODEL

```contract
LABEL_MODEL claude-opus-5-5
```

Model ID for the isolated reader. This setting cannot enable scanning.

Learn about [label draft](learn.md#label-draft).

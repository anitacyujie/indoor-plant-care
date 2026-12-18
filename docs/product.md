# Product

> Current API rules. Brand, name, role and form are enough to register a product; NPK and directions are optional, and supplied values are checked in full.

Start with the [Product concept](learn.md#product).

The private catalogue requires an [owner session](learn.md#owner-session) for every operation. Enter label details manually.

```text
  form / JSON  ───► POST /products ───► ProductCreate ───► products
                    PUT  /products/{product_id} ► ProductReplace    product_formulations
                                                                    product_label_directions
                    GET  /products[/{product_id}] ◄── ProductRead ◄──┘
                    DELETE /products/{product_id}
```

## 1. Shape (API)

Defined in `backend/app/products/schemas.py`. `ProductCreate` is what `POST` accepts and `ProductReplace` what `PUT` accepts; `ProductRead`, what both return, is shaped differently (see [the read shape](#read-shape)).

```json
{
  "brand": "Dyna-Gro",
  "name": "Foliage-Pro",
  "role": "fertilizer",
  "physical_form": "liquid",
  "npk": {"n": 9, "p": 3, "k": 6, "basis": "oxide"},
  "label_directions": [
    {"application": "soil", "amount": 0.25, "amount_unit": "tsp", "water_volume": 1, "water_unit": "gal",
     "frequency": {"kind": "every_watering"}, "use": "maintenance", "details": ""},
    {"application": "soil", "amount": 1, "amount_unit": "tsp", "water_volume": 1, "water_unit": "gal",
     "frequency": {"kind": "interval", "days": 30}, "use": "monthly", "details": ""}
  ],
  "notes": "Urea-free."
}
```

| Field | Type | Rules |
|---|---|---|
| `brand`, `name` | text | Required; surrounding spaces are stripped; may not be blank |
| `role` | `fertilizer` / `supplement` | Required |
| `physical_form` | `liquid` / `soluble_powder` / `granules` | Required, never `null` |
| `npk` | object or `null` | Optional on `POST`; on `PUT` it must be stated, `null` clears it |
| `npk.n`, `npk.p`, `npk.k` | decimal | 0-100, at most 2 decimal places |
| `npk.basis` | `oxide` / `elemental` | Required, no default |
| `label_directions` | list | Optional on `POST` (defaults to `[]`); on `PUT` it must be stated, `[]` clears it |
| `notes` | text | Optional, defaults to `""` |

Each **label direction** is one dose and how often to apply it, in the units printed on the label:

| Field | Type | Rules |
|---|---|---|
| `application` | `soil` / `hydroponic` / `foliar` | Required. How the direction is applied: watering plants in soil, a hydroponic or semi-hydro reservoir, or a leaf spray |
| `amount` | number | Greater than 0 |
| `amount_unit` | `ml` / `g` / `tsp` / `tbsp` / `fl_oz` / `cup` / `pump` / `drop` | |
| `water_volume` | number | Greater than 0 |
| `water_unit` | `L` / `gal` / `qt` / `pt` / `cup` / `fl_oz` | |
| `frequency` | `{"kind": "interval", "days": N}`, `{"kind": "every_watering"}`, or `{"kind": "as_needed"}` | `days` is a whole number greater than 0, and only allowed for `interval`. A `foliar` direction cannot be `every_watering` |
| `use` | text or `null` | What the direction is for, e.g. "maintenance" |
| `details` | text | Optional, defaults to `""`. The rest of the instruction as printed, e.g. "for the first 2 or 3 waterings" |

A minimal product is `{"brand": "Acme", "name": "Grow", "role": "supplement", "physical_form": "liquid"}`. `PUT` replaces everything, so it must state `npk` and `label_directions` even when they do not change: leaving one out returns 422 instead of clearing the label data. To change a basic detail, send the stored NPK and directions back.

Rule across directions: when **one application** has several directions, each needs a `use`, and no two may share one (ignoring case), so the user can tell them apart. A soil and a hydroponic direction are told apart by their application and need no `use`.

### Read shape

Reads show what the product is on the product and its composition under its formulations, oldest first. Every product has one formulation until versions arrive in T08; the write shape keeps `npk` and `label_directions` at the top level until then. Directions are elided here:

```text
{
  "id": 1,
  "brand": "Dyna-Gro",
  "name": "Foliage-Pro",
  "role": "fertilizer",
  "physical_form": "liquid",
  "notes": "Urea-free.",
  "created_at": "2026-12-16T08:00:00Z",
  "formulations": [
    {"id": 1, "npk": {"n": 9, "p": 3, "k": 6, "basis": "oxide"}, "label_directions": ["..."]}
  ]
}
```

| Field | Type | Rules |
|---|---|---|
| `role` | `fertilizer` / `supplement` | As written; migrated `additive` products read as `supplement` |
| `physical_form` | `liquid` / `soluble_powder` / `granules` or `null` | `null` means unknown; only migrated supplements have it, until a `PUT` fills it in |
| `formulations` | list | Each with its `id`, `npk` (object or `null`) and `label_directions` in label order |

All objects reject unknown fields, so a typo such as `"dilutoin"` is an error rather than silently ignored.

## 2. Design decisions

**NPK is stored as printed.** Each number is the percent on the label (9-3-6 means 9 % N), so 9-3-6 and 3-1-2 stay different products even though their ratio is the same; a ratio would lose the concentration.

**`Decimal`, not float.** With floats, a valid label such as 0.2-83.9-15.9 adds up to slightly more than 100, and values pick up binary rounding error. `Decimal` keeps each value exactly as printed. In JSON the values are numbers (`9`, `0.25`), not Pydantic's default strings.

**The NPK total is not checked.** P and K are usually printed as oxide equivalents (P2O5, K2O), so the three numbers do not add up to a share of the product, and no rule says they cannot exceed 100. Each value is only checked against 0-100. Values that are possible but unusual (above the strongest known materials) are planned as soft warnings; thresholds and sources are in `docs/ideas.md`.

**`basis` is required, with no default.** The US and Canada print P and K as oxides; the EU defaults to oxides but allows elements; Australia prints elements. A default would silently mislabel data from the other countries. Sources: Canada's Fertilizers Regulations, EU Regulation 2019/1009 Annex III, Australia's National Code of Practice for Fertilizer Description and Labelling.

**Dose and frequency stay together.** Labels often give several pairs ("1/4 tsp per gallon every watering, or 1 tsp per gallon monthly"); separate fields would lose which dose goes with which frequency.

**Frequency is a discriminated union.** `kind` decides which shape applies, like a sealed interface with three records in Java. "Every watering" and "as needed" are not a number of days, so each is its own kind instead of `days: null`. `as_needed` exists because some directions print no schedule (a leaf spray for deficient plants); without it the user would have to invent one.

**Each direction says how it is applied.** The application field distinguishes soil, hydroponic and foliar directions.

**Flat list, grouped in the UI.** The API keeps one list of directions, each with its `application`, rather than nesting them under `soil` / `hydroponic` / `foliar`. It matches the table (one row per direction), keeps the label's order, and correcting a wrong application is one field instead of moving the direction between lists. Grouping for display is the UI's job.

**`details` is free text.** Labels print conditions no field can hold ("for the first 2 or 3 waterings", "spray with fresh water the next day"). They are for the user to read; nothing computes with them, so a structured field (e.g. a maximum number of applications) waits until a care plan needs one.

**Units are stored as printed.** Entering what the label says is less error-prone; converting (tsp per gallon to ml per litre) belongs in code when doses are calculated.

## 3. Tables

Defined in `backend/app/products/models.py`; migrations in `backend/migrations/versions/`.

**`products`**: what the product is.

| Column | Notes |
|---|---|
| `id` | Primary key |
| `brand`, `name`, `notes` | |
| `role` | `fertilizer` or `supplement` |
| `physical_form` | `liquid`, `soluble_powder` or `granules`; NULL means unknown, which only legacy supplements have |
| `created_at` | UTC |

CHECK constraints repeat the single-row schema rules, so writers other than the API (scripts, imports) cannot break them either: brand and name not blank; role and form from their lists. A unique index on `lower(brand), lower(name), coalesce(physical_form, '')` makes the same product entered twice, in any case, a conflict, while a liquid and granules may share a name ([ADR 0006](adr/0006-physical-form-in-product-identity.md)). `coalesce` makes two unknown forms collide too. That an unknown form also collides with a known one spans rows, so the API checks it.

The API always writes a known form; only products migrated from the old combined `type` (`additive` became a supplement of unknown form) lack one. NPK is optional for both roles.

**`product_formulations`**: one composition of a product. Every product has exactly one until versions arrive in T08; products registered before formulations got one each, with the product's NPK and directions.

| Column | Notes |
|---|---|
| `id` | Primary key |
| `product_id` | Foreign key, `ON DELETE CASCADE`: a product takes its formulations with it |
| `npk_n`, `npk_p`, `npk_k` | Integer hundredths (9.25 is stored as 925) through `HundredthsDecimal`, because SQLite stores NUMERIC as floating point |
| `npk_basis` | |

CHECK constraints: basis from its list; the four NPK columns all set or all empty; each value 0-10000 hundredths.

Downgrading to the tables without formulations refuses, before changing anything, data they cannot hold: a product with no formulation or several, a fertilizer without NPK, a role and form with no combined `type` (granules, a supplement with a form, a fertilizer without one), or one brand and name in two forms.

**`product_label_directions`**: one row per direction, linked to its formulation.

| Column | Notes |
|---|---|
| `formulation_id` | Foreign key, `ON DELETE CASCADE`: a formulation takes its directions with it. Positions are unique per formulation |
| `position` | The order on the label; a table has no order of its own |
| `application` | `soil`, `hydroponic`, or `foliar`; `foliar` cannot be `every_watering` |
| `amount`, `amount_unit`, `water_volume`, `water_unit` | |
| `frequency_kind`, `frequency_days` | The union in table form: days only for `interval`, and then greater than 0 (guarded with `IS NOT NULL`, since a NULL result passes a CHECK); none for `every_watering` and `as_needed` |
| `use` | Not blank when set; unique per formulation and application, ignoring case (`formulation_id, application, lower(use)`); several NULLs are allowed |
| `details` | Not NULL, defaults to `""` |

"Several directions for one application each need a `use`" spans rows, which a CHECK cannot see, so only Pydantic enforces it.

## 4. Endpoints

See the [Product operations](reference.md#post-products).

**Conversion.** The API nests what the tables keep flat (`npk` is four columns; `frequency` is two), and the write API's `type` is two columns, so `fill_product` and `product_to_read` convert by hand in both directions.

**Duplicates are decided by the unique index**, not by a lookup before the insert, which two concurrent requests could both pass. `commit_or_conflict` (in `app/core/api.py`) turns that index's violation into `409`; any other integrity error means validation let bad data through, so it becomes a `500`.

**An unknown form beside a known one** spans rows, so `POST` and `PUT` look it up before changing anything and answer `409` ("one of them has an unknown form"). `PUT` leaves the product itself out of the lookup, so an unknown form can be filled in. `PUT` also refuses (`409`) a product with several formulations, which only a direct write can create before versions arrive in T08: rewriting one would drop the others' directions. Two concurrent requests could both pass the lookup; a single grower does not send those ([ADR 0006](adr/0006-physical-form-in-product-identity.md)).

**Listing order.** `GET /products` sorts by brand, then name, ignoring case; products sharing both sort by form id, unknown last.

**Replacing directions on PUT.** SQLAlchemy inserts new rows before deleting old ones, so directions that keep their `use` or position would hit the unique indexes. The formulation keeps its ID; its old directions are removed with one direct `DELETE`, inside `session.no_autoflush`, so no field change is sent early and a duplicate name still fails at commit as `409`.

## 5. AI draft from a label photo

The private application [disables photo scanning](reference.md#post-productsdraft). The following flow runs in isolated regression tests with a fake provider.

```text
photo ─► size and format check ─► read_label (Claude) ─► LabelExtraction ─► draft_from_extraction ─► LabelDraftResponse
          413 / 415, no model call    422 / 502 / 503                          DraftProduct validates
```

The isolated route accepts one to four JPEG, PNG, GIF or WebP files up to 7 MiB each. See [photo cases and error responses](qa/label_reading.md).

**`LabelExtraction`** is what the model returns (structured output). It is looser than `DraftProduct` on purpose: a field the label does not show, or that cannot be read, is `null` rather than guessed. Each direction keeps its `source_text` (the instruction as printed), and the model lists `uncertain_fields` it read but is not sure of.

**What the prompt reads** ([current prompt](../backend/app/label_reading/reader.py)). Directions for indoor plants: soil, hydroponic, and foliar. Outdoor and equipment (siphon mixer, injector) directions go to `skipped_directions` with a reason. "Do not infer" has four stated exceptions, each visible to the user:
- **Ranges:** the lower dose and the longer interval, listed in `lower_end_fields` for review.
- **Context:** a line that leaves out the water volume or frequency takes it from the line just before it.
- **Application:** a heading ("Hydroponics:") applies to the lines under it; a houseplant heading means soil; with no heading, soil, listed in `uncertain_fields`.
- **Frequency:** when none is printed, a hydroponic dose is `every_watering` (it is the strength of the nutrient solution) and a leaf spray is `as_needed`; anything else stays null.

`use` is left null when a direction is the only one for its application. `details` is the rest of the instruction word for word, without the dose, the frequency, or what it is for.

**The draft.** `draft_from_extraction` checks for missing fertilizer NPK and empty directions independently. If either is missing, it also validates supplied fields through `DraftProductFields`. Otherwise it validates the draft through `DraftProduct`. Both keep the product shape from before T05 (combined `type`, NPK required for fertilizers, at least one direction), since scanning is deferred and manual registration no longer needs these. If everything passes, `product` is the ready draft; otherwise `product` is `null` and `problems` lists each missing or invalid field with its location (e.g. `npk.basis`, `label_directions.0.amount_unit`). No default is filled in and no value is rounded, so nothing is invented on the model's behalf.

**The call record.** Each response includes the model requested and the model that served it (a server-side fallback can re-run a declined request on another model), the prompt version, input and output tokens, latency, and cost at list price. Every call also logs one line with these, without the image.


Code, in `backend/app/label_reading/`: `reader.py` (prompt, model call, cost), `drafts.py` (draft), `schemas.py` (`LabelExtraction`, `LabelDraftResponse`), `router.py` (endpoint).

## 6. Tests

The test plan, with every rule, its cases, the tests that check it, and its mutation result, is in [`docs/qa/products.md`](qa/products.md) (products) and [`docs/qa/label_reading.md`](qa/label_reading.md) (the AI draft).

<a name="7-open-questions-and-work-in-progress"></a>

## 7. Deferred work

- Label evaluation is deferred. See the [scope decision](PRD.md#deferred-label-scanning).
- **Which directions fit semi-hydro** is decided with care plans, not here.
- **Deferred**: NPK soft warnings, w/w vs. w/v basis for liquids (needed for dose math), secondary nutrients and micronutrients as fields, keeping the upper end of a range, optimistic locking for concurrent edits, per-field error locations for list-wide rules. See `docs/ideas.md`.

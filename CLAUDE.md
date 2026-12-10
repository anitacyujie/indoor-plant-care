# Plant Care Guide

A lightweight care-management tool for experienced indoor plant growers. It organizes fertilizer and care products, reusable care plans grouped by plant genus, and a low-effort log of what was actually done.

It deliberately does not ask users to register every plant. People with dozens or hundreds of plants think in groups (usually by genus, with variegated plants handled separately), and the products they use matter more than per-plant profiles.

This is a portfolio project. The owner will put it on her resume and explain it in interviews, so code quality, tests, and her understanding of every design decision matter more than speed.

## Working agreement

- Reply in Chinese. Keep code, identifiers, commit messages, and docs in English.
- The owner has backend experience in Java and is new to Python and React. Explain new concepts briefly, using Java comparisons where helpful.
- Before any non-trivial change, propose the approach and wait for approval.
- After each change, explain what was done and why, so she can defend it in an interview.
- Keep changes small and focused; one logical change per commit.
- Testing is the owner's strength: she leads test design. Claude drafts tests and, before committing, lists every test with its cases for her review.
- Tests are written from the QA plans in `docs/qa/` (strategy in `README.md`, one plan per feature). Before writing tests, add or update the rules in the feature's plan (id, technique, cases) for her review; record each mutation result there.
- Run `docs/checklist.md` before every commit and again when a feature is done, and report each item as ✓, ✗, or n/a. The pre-commit hook (`.githooks/pre-commit`, enabled with `git config core.hooksPath .githooks`) runs the automatable part; never bypass it with `--no-verify`.
- Never commit secrets. API keys and other config go in `.env` (git-ignored) and are read from environment variables. Keep a `.env.example` with placeholder values.
- Run tests from `backend/` with the virtual environment active: `python -m pytest -v`.

## Product principles

- Products and plans first. Pots are lightweight (a name in a group, for tracking when each was last watered or fed); detailed plant profiles stay out of the MVP.
- Plans attach to groups. A group is whatever set of plants the user cares for the same way, not a fixed taxonomy level: one genus, several genera, or a family. Variegated plants usually get their own group because they are fed more weakly, but the user decides.
- Logging takes one or two steps.
- Plans and history are separate: editing a plan never changes past logs.
- Product label data is shared and non-personal; personal plans and logs are the only private data (data minimization).
- AI only drafts; the user confirms before anything is saved. Deterministic math (e.g., dilution for a given volume) is done in code, never by AI.

## Data model

- **Product**: brand, name, type (liquid fertilizer, soluble powder, additive), NPK with its basis (oxide or elemental), label directions (application `soil` / `hydroponic` / `foliar`, dose per volume of water, frequency, a `use` name when one application has several, and `details`: the rest of the instruction as printed), notes. Shared across users.
  - `application` lets a care plan offer only the directions that fit a group's growing medium. The API keeps directions in one flat list; the UI groups them by application.
- **Group**: name (unique ignoring case; the UI pre-fills it from the chosen taxa and variegation, and the user may edit it), one or more taxa (genus or family, from the reference list or `other`), variegation (`none` / `variegated` / `mixed`), an optional growing medium, notes (e.g. a moss pole). No list of individual plants.
  - Why not one group per genus or family: care dimensions group differently. Aroids (Monstera, Philodendron, Anthurium) share a growing medium, but Philodendron and Anthurium want more humidity than Monstera and pothos.
- **GrowingMedium**: name (unique), method (`soil` / `semi_hydro` / `hydro`), components with parts (a fixed list of ids plus `other` with a name), notes. Defined once and shared by any number of groups, the way plans share products.
  - `method` is separate from components: the same LECA can loosen a soil mix or be the whole semi-hydro medium, and those are cared for differently (reservoir, feeding at every watering).
  - `soil` and `semi_hydro` need at least one component; `hydro` may have none (water only). Sphagnum moss alone (e.g. for orchids) is `soil` with one component.
  - Each component appears at most once per medium; `other` names are compared ignoring case, with spaces and hyphens treated as underscores, and may not repeat a listed id (use the listed id instead).
- **Taxa reference list** (`backend/data/taxa.json`, reference data versioned in git, not in the database; loaded and validated once at startup): genera and families with each genus's family, aliases, and common names (en / zh). The user picks a genus by its scientific or common name and the family follows, so nobody needs to know families. The app may suggest an existing group with the same family, but never assigns a group by itself (same family does not mean same care).
  - Genera whose names changed recently keep the familiar name as the entry and list the new name as an alias (Calathea / Goeppertia, Sansevieria / Dracaena, Saintpaulia / Streptocarpus, Schefflera arboricola / Heptapleurum).
  - Family per genus is checked against a taxonomic database (GBIF) and candidate genera come from extension houseplant lists; every entry needs a source.
- **CarePlan**: belongs to a group; product, dose (amount per volume of water), trigger, status (active, paused, archived).
  - Trigger is either `interval` (every N days; shows in Upcoming) or an event such as `repot` (shown when that event is logged).
  - A group can have several plans, e.g., a routine fertilizer plus a repotting fertilizer.
- **Pots** (direction agreed, details open): a group has optional, lightweight pots (just a name such as "living room Philodendron"), because pots in one group dry out at different rates. Groups own how (plans, medium); pots own when (last watered, last fertilized). Watering is decided by touch and pot weight, so the app records and sorts by days since watering instead of predicting it; logging stays one or two steps (tick several pots, then "watered"). Open: whether fertilizing is logged with watering or on its own.
- **CareLog**: group, action (fertilize, repot, water, ...), timestamp, notes, optional plan reference, and a snapshot of the product and actual dose used. Logs must stay correct after the plan is edited.

## Conventions

- All Pydantic schemas reject unknown fields (`StrictModel`, `extra="forbid"`), so typos are errors instead of silently ignored data.
- Datetimes are stored in UTC (`UtcDateTime` rejects naive datetimes).
- Decimals are stored exactly as integer hundredths (`HundredthsDecimal`), since SQLite stores NUMERIC as floating point.
- The database repeats single-row rules from the Pydantic schemas as CHECK constraints. In a CHECK, guard nullable columns with `IS NOT NULL`: a NULL result passes the check.
- SQLite needs `PRAGMA foreign_keys = ON` on every connection for foreign keys and `ON DELETE CASCADE` to work; `create_db_engine` does this.
- Migrations run by hand (`alembic upgrade head`), never at app startup. Generated migrations must be reviewed; autogenerate does not detect CHECK constraint changes and skips expression indexes (e.g. `lower(brand)`) on SQLite. `test_migrations_match_models_checks_and_indexes` compares both against the models.
- Deletes cascade from parent to child only (a product takes its label directions with it; deleting a direction keeps the product).
- When replacing child rows that have unique constraints, delete the old rows with one direct `DELETE ... WHERE parent_id = ?` (a flush would insert the new rows before deleting the old ones), and do the whole update inside `session.no_autoflush`, so no field change is sent before commit, where the caller turns conflicts into 409. Test that other parents' rows are untouched.
- Every rule is checked by a targeted mutation (break the code, confirm the test for that rule fails, restore). Mutants that change no behavior are noted as equivalent rather than "fixed" with tests.
- Taxa ids are never removed or renamed once released: groups refer to them and the database cannot enforce it (no foreign key). A renamed genus keeps its entry and gets the new name as an alias. Keep families and genera sorted by name.
- Deferred ideas: `docs/ideas.md`.

## Tech stack

- Backend: Python + FastAPI, in `backend/`, virtual environment at `backend/.venv`, dependencies in `backend/requirements.txt` and `backend/requirements-dev.txt`
- Code is packaged by feature: `backend/app/<feature>/` holds `schemas.py` (Pydantic), `models.py` (tables), and `router.py` (endpoints). Features: `products`, `label_reading`, `growing_media`, `taxa`. Shared pieces are in `app/core/` (config, database, shared types and columns, router helpers). Tests mirror this in `backend/tests/<feature>/`. Developer tools (e.g. the pre-commit checks) are in `backend/tools/`.
- Validation: Pydantic schemas in each feature's `schemas.py`; shared types in `app/core/schemas.py`
- LLM: Anthropic Python SDK (`anthropic`, pinned to 1.x), default model `claude-opus-5-5`, set by `LABEL_MODEL`. Config in `backend/app/core/config.py` from environment variables and the git-ignored `backend/.env` (template: `backend/.env.example`).
- Database: SQLite to start, PostgreSQL later; SQLAlchemy 2.0 ORM (tables in each feature's `models.py`; `app/all_models.py` imports them all for Alembic), Alembic migrations in `backend/migrations/`
- Frontend: React + Vite, PWA (later, in `frontend/`)
- Tests: pytest (unit and API), Playwright (end-to-end)
- Infra (later): Docker + docker-compose, GitHub Actions CI/CD, cloud deployment, Prometheus + Grafana
- Single user, no accounts, for now
- Dev machine: Windows, PowerShell, VS Code

## Roadmap

The owner's target role is AI evaluation/quality engineering, with LLM application engineering as the fallback. The evaluation system is the project's main story: AI features are what it tests, and product and infrastructure work is kept to what the evals need. Each step ends in a working, demoable state.

1. **AI 1: label photo to Product draft.** Claude reads a fertilizer label photo and drafts a Product (structured output, validated by the Pydantic schema, confirmed by the user before saving). With an evaluation set of real label photos and owner-checked answers, measuring per-field accuracy. Depends only on Product, which is done.
   - The model transcribes what the label shows into a looser `LabelExtraction` (fields may be empty: not printed or unreadable; never guessed), and the server validates it against `ProductCreate` and reports what the user must fill in. The model never writes to the database.
   - Many labels need more than one photo (analysis on the front, directions on the back), so one request takes 1 to 4 photos of the same label, each introduced as "Photo N:". An eval case is one product: its photos and one answer.
   - One request is one product. The model reports `products_shown` before transcribing; more than one product (several bottles of the same product count once), or none, is refused with 422 instead of drafted, since fields from two labels could be mixed into one plausible product. A photo with two products is an eval case whose expected result is this refusal.
   - Eval files are in `backend/evals/`: `cases.yaml` (the cases), `ground_truth/<product>.json` (owner-checked expected readings, in the `LabelExtraction` shape without `products_shown` and `uncertain_fields`), and `photos/`. The folder is not called `labels/`, which in ML means the ground truth.
   - Photos are git-ignored: too large for git history. Only the owner can run the eval until they are stored elsewhere; ground truth and eval code are tracked.
     - Folders by source, reported separately: `own/` (the owner's photos), `others/` (other people's real photos), `web/` (product images; easier than real photos, so never in the headline numbers).
     - Names are `<product>-<n>-<conditions>-<content>.<ext>`. `<product>` is the name printed on the label (`superthrive-foliage-pro`), with `-x2` for several bottles of the same product and `a-and-b` for two different products (expected: refused). `<n>` is unique per product and never reused or renumbered once cases refer to it.
     - Conditions, tagged only when they affect reading: `clean`, `glare`, `angled`, `rotated`, `blurry`, `dark`, `overexposed`, `shadow`, `small`, `cropped`, `color_cast` (e.g. purple grow lights), `dirty`, `worn`, `curved`, `obstructed`. Content: `dir` (directions), `ana` (guaranteed analysis), `both`, `front` (brand and name only).
   - Unit tests mock the Claude client (no network, no cost); the eval calls the real model, runs by hand until the CI gate (step 5), and reports per-field accuracy, cost, and latency.
   - Indoor directions are read: soil, hydroponic, and foliar. Outdoor and equipment (siphon mixer, injector) directions go to `skipped_directions` with a reason, and the UI lists them and says these are not supported yet.
   - When a label prints no frequency, a hydroponic dose is `every_watering` (the strength of the solution) and a leaf spray is `as_needed`; anything else stays empty. A direction's application follows its heading; with no heading it is `soil`, listed in `uncertain_fields`.
   - A range on the label ("1/4 to 1/2 tsp", "once or twice a month") is filled with the lower dose and the longer interval, since underfeeding is safer, and listed in `lower_end_fields`; the UI says so and invites the user to change it.
   - Record cost, latency, and tokens for every call; version the prompt and record it with each eval run; compare models (e.g. Opus vs. Haiku) on accuracy and cost.
   - The eval set has about 30 real labels, with results broken down by condition (glare, handwriting, non-English). Each label runs several times to measure how much the output varies between runs.
2. **Severity-weighted scoring.** Errors do not cost the same: a wrong brand is an annoyance, a wrong dose can burn roots. Report a separate error rate for high-risk fields (dose, frequency) instead of relying on overall accuracy.
3. **Failure analysis and regression cases.** Classify failures (misread, omitted, invented), and add each real failure to the eval set, the way a production bug gets a regression test.
4. **Adversarial testing.** Instructions printed on a label (prompt injection) must be treated as label text, and an illegible label must leave fields empty instead of guessing.
5. **CI regression gate.** GitHub Actions runs the unit tests on every push, and the evals when the prompt or model changes (they cost money); a result below the baseline blocks the merge. Feature-branch + pull request workflow from here.
6. **Production signals.** Store each draft and compare it with what the user saved: edits are evidence of model errors, so they can reveal degradation that the eval set misses. Add per-call traces of cost and latency. Real signals need the frontend (step 9).
7. **Minimal groups, pots, and the care log.** Only what AI 3 needs. Groups own how plants are cared for (plans, growing medium); lightweight pots inside a group own when (last watered, last fertilized). See "Pots" under Data model. Includes the test that editing a plan does not change past logs.
8. **AI 3: natural-language quick logging as the second system under test** (e.g. "fertilized variegated Monstera, 1 ml" becomes a confirmed log entry; tool use). Evaluate behavior as well as the final result: the right tools with the right arguments, and nothing written without confirmation.
9. **Minimal frontend and docs** (React + Vite): upload a label photo and confirm the draft, log in natural language. Finish the README and architecture diagram.

Later, only if time allows:

- **AI 2: draft a care plan and growing medium** for a new group from multiple web sources, with sources, consensus, and disputed points; evaluate whether answers are supported by their sources.
- Docker and docker-compose, then mutation testing (mutmut) in the backend container; see `docs/ideas.md`.
- Cloud deployment to a public URL, then Upcoming reminders via PWA push (needs HTTPS).
- Playwright E2E for the main flows.
- Prometheus + Grafana dashboards with the four golden signals and one or two alerts; a failure drill with an RCA and a runbook.

## Current status

- Dev environment ready: Python 3.13, Git, VS Code, Claude Code. Repo: `indoor-plant-care`.
- Backend foundation: FastAPI with `/health`; SQLAlchemy and Alembic; `get_session` request dependency; pytest with shared fixtures (`product` data, `session` on an in-memory database, `client` with `get_session` overridden).
- The previous direction (per-species care guides, per-plant tables) was removed and the migration chain reset, since nothing was ever deployed.
- **Product: done.**
  - Schema `ProductCreate` / `ProductRead`: NPK as `Decimal` (0-100, at most 2 decimal places, JSON numbers) with a required `basis`; the total is not checked, since P and K may be oxide equivalents. Frequency is `interval` (days), `every_watering`, or `as_needed`; a `foliar` direction cannot be `every_watering`. Several directions for one application each need a distinct `use` (case-insensitive).
  - Tables `products` (NPK in four columns, unique brand + name ignoring case) and `product_label_directions` (ordered by `position`, deleted with their product), with CHECK constraints mirroring the schema.
  - API: `POST /products` (201, 409 on duplicate brand + name), `GET /products` (sorted by brand, then name, ignoring case), `GET /products/{id}`, `PUT /products/{id}` (replaces fields and all label directions), `DELETE /products/{id}` (204). Conversion between the nested API shape and the flat tables is in `app/products/router.py`.
  - NPK soft warnings are deferred until the core works; thresholds and sources are in `docs/ideas.md`.
- Medium components (`MediumComponent`) are a fixed list of ids (matched exactly, like an enum, including `pon` and `leca` for semi-hydro) plus `other` with a user-given name.
- **GrowingMedium: done.** Schema, tables (`growing_media`, `growing_medium_components`; components have no position and are read most parts first, then by name), and `/growing-media` with the same five endpoints as products. Routers share `get_or_404` and `commit_or_conflict` from `app/core/api.py`.
  - Deleting a medium is unrestricted for now; once groups refer to media, a medium in use must be refused (409).
- Group design agreed (see Data model).
- Taxa list done: 72 genera in 31 families, each with a source; families checked with GBIF. Ctenanthe was left out until a source is found.
- AI 1 in progress: `POST /products/draft` works with prompt `label-v6` and takes 1 to 4 photos of one product (form field `photos`). label-v6 starts `notes` with the analysis beyond the NPK totals (other nutrients and the forms printed under each, including nitrogen forms) in a fixed, parseable sentence, so it can later move to structured fields. Prompt versions have not yet been compared on the eval. The first eval case is a SUPERthrive Grow label (hydroponic, soil, foliar, and skipped directions on one label).
- QA: strategy and per-feature test plans in `docs/qa/` (rules traced to tests; gaps: the AI 1 eval set, a test that released taxa ids are never removed); checklists in `docs/checklist.md`; pre-commit hook runs tests and refuses `.env`, database files, and keys.
- Next: the AI 1 eval set, then severity-weighted scoring. Groups, pots, and the care log wait until step 7. Which label directions fit semi-hydro (likely the hydroponic ones) is decided with care plans.

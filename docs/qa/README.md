# QA strategy

[Spec #2](https://github.com/anitacyujie/indoor-plant-care/issues/2) defines v0.1. Follow the owning ticket for the change under test. Update the affected rules when a product decision changes. Use Git history to recover earlier expectations.

- [Workspace](workspace.md) maps user stories to proposed journeys and acceptance cases.
- [Products](products.md) defines registration and formulation rules. [Label reading](label_reading.md) checks the existing reader independently.
- [Core](core.md), [growing media](growing_media.md) and [taxa](taxa.md) cover persistence and catalogue regressions.
- [Tooling](tooling.md) and [documentation](documentation.md) cover repository checks.

## 1. Goal

**Every rule the product promises is enforced in code and checked by at least one test that fails when the rule is broken.**

In particular:

1. **No bad data is saved.** Every validation rule in a Pydantic schema is checked at the boundary values, and every rule the database repeats (CHECK, unique index, foreign key, cascade) is checked against the table directly, without the schema in front of it.
2. **AI only drafts.** Nothing the model returns is saved without the user confirming it; a missing or unreadable value becomes a problem for the user, never a guess.
3. **History does not change.** Changes to labels and defaults preserve recorded snapshots. Explicit corrections, deletion and undo affect only the intended events.
4. **The database schema matches the models.** Migrations produce exactly the tables, CHECK constraints and indexes the models declare.
5. **No secrets in git.** API keys stay in the git-ignored `.env`.

"Checked" means proven by a targeted mutation: break the rule in the code, see the test fail, restore. A mutant that changes no behaviour is recorded as equivalent instead of being "fixed" with a test.

## 2. Scope

| v0.1 acceptance | Regression only | Deferred |
|---|---|---|
| Owner access, demo isolation, mobile pot list and batch actions | Existing catalogue operations outside changed rules | Public signup, group management and public deployment |
| Manual registration, migration, versions and doses | Fake-client draft validation and provider errors | Live scanning and model evaluation |
| Retry, corrections, undo, retention and recovery | Taxa, media, tooling and documentation | Automated care predictions and formal experiments |

## 3. Risks

Ranked by how much harm they would do and how likely they are. Each feature plan lists its own risks under these headings.

| # | Risk | Harm | Main defence |
|---|---|---|---|
| R1 | Invalid data is saved (partial NPK or a negative dose) | Wrong feeding advice later; data hard to clean up | Schema tests at boundaries + table tests for every CHECK |
| R2 | A rule exists in the schema but not in the database, or the other way round | Data written outside the API (migrations, scripts) breaks the rules | Table tests that bypass the schema; migration comparison test |
| R3 | The AI fills in a value the label does not show | The user trusts a made-up dose | Draft tests: check missing fields against the current draft contract |
| R4 | An update damages other rows (replacing one product's directions touches another's) | Silent data loss | "Keeps other rows" tests for every replace and delete |
| R5 | Migrations drift from the models | Production database differs from what tests use | `test_migrations_match_models*` |
| R6 | A secret is committed | Leaked API key, cost | Pre-commit hook (`docs/checklist.md`) |
| R7 | An external failure (model API down, refusal, cut-off answer) becomes a 500 or a wrong draft | Confusing errors, lost work | Reader and endpoint tests for each failure, mapped to 422 / 502 / 503 |
| R8 | Reference data is invalid or changes ids | Records point at a genus that no longer exists | Taxa schema tests; startup validation; id stability (see `taxa.md`) |
| R9 | Access or installation isolation fails | Private data exposed or reset | Server-side access matrix and independent fixtures |
| R10 | Incorrect care effects or replay | Wrong dates or duplicate entries | Atomicity, snapshots and effective history |
| R11 | Mobile context is lost | Wrong targets or repeated actions | Mobile journeys including failure and retry |
| R12 | Retention or restoration fails | Data loss or expired data retained | Controlled time and direct storage checks |
| R13 | Documentation or tooling drifts | Incorrect instructions or blocked valid changes | Contract checks, links and control fixtures |
| R14 | An unintended provider call occurs | Data leaves the installation or incurs cost | Disabled reader and fake clients |

## 4. Test levels

| Level | What it checks | Where | Database / network |
|---|---|---|---|
| Schema (unit) | Pydantic rules, boundaries, error cases | `tests/<feature>/test_*_schema.py` | none |
| Table | CHECK constraints, unique indexes, foreign keys, cascades, ordering | `tests/<feature>/test_*_table.py` | in-memory SQLite (`session` fixture) |
| Conversion | API shape to table rows and back; replacing child rows | `tests/<feature>/test_*_conversion.py` | in-memory SQLite |
| API | Endpoints, status codes, nothing saved on error, other rows untouched | `tests/<feature>/test_*_api.py` | in-memory SQLite (`client` fixture) |
| AI (unit) | Prompt and request shape, error mapping, cost, draft building | `tests/label_reading/` | fake Claude client (`fake_anthropic.py`), no network, no cost |
| Migration | Migrations match the models, including CHECKs and expression indexes; downgrade | `tests/test_migrations.py` | temporary SQLite file |
| Eval | AI accuracy per field, cost, latency, by prompt version and model | `backend/evals/` (deferred) | real model, run by hand |
| End to end | Sign-in, selection, quick actions, recovery and undo | proposed W09, W17, W21, W24 and W28 | synthetic mobile browser fixtures |

Each level checks what only it can: a table test proves the database rejects bad rows on its own, so it inserts rows directly instead of going through the schema; an API test proves the wiring, so it does not repeat every schema boundary.

## 5. Test design techniques

- **Boundary values:** for every limit, test just inside and just outside (e.g. NPK 0 and 100 accepted, -0.01 and 100.01 rejected; interval 1 day accepted, 0 rejected).
- **Equivalence classes:** one case per class of input that the code treats the same way (e.g. each `application` value; each unknown value class: wrong case, typo, empty).
- **Decision tables:** for rules that combine fields (e.g. role × absent, complete or partial NPK; `application` × `frequency`; `method` × components present).
- **Error guessing from the domain:** labels with ranges, fractions, several directions, units the app does not support.
- **Isolation:** every replace or delete has a test that another parent's rows are untouched.
- **Targeted mutation:** see the Goal; the result is recorded in the feature plan.

## 6. Conventions

- Test names state the behaviour, e.g. `test_manual_registration_rejects_partial_npk`, not `test_product_3`.
- Shared fixtures are in `backend/tests/conftest.py`: `product` and `medium` (valid API data), `session` (in-memory database), `client` (API with `get_session` overridden).
- `pytest.mark.parametrize` for equivalence classes; each case gets a readable id.
- Unit tests never call the network or cost money; the eval is the only place the real model is called.

## 7. Requirement IDs and traceability

Each rule in a feature plan has an id (`PRD-12`, `GM-03`, ...) and names the tests that check it as `file::test`. Use the current rule ID when its meaning changes. Mark changed acceptance cases pending with a dash until reviewed, implemented and mutation-checked. Do not credit superseded assertions toward the new rule. A rule without a test is listed under **Gaps** in its plan, with a decision: test it now, or record why not.

Mutation column values:
- `✓ YYYY-MM-DD`: checked and recorded on that date.
- `pre-QA`: checked per commit before this document existed, not recorded per rule. Re-check when the rule's code changes.
- `—`: not checked yet.
- `equivalent: <why>`: the mutant changes no behaviour.

## 8. Entry and exit criteria

**Before writing tests for a change (entry):**
- The rule is written in the feature plan, with its id, technique and cases.
- The owner has reviewed the cases.

**Before a feature is done (exit):**
- Every rule in the feature plan has a passing test and a mutation result.
- No open gaps, or each gap has a recorded decision (in the plan or in `docs/ideas.md`).
- The full suite passes. Reader regressions use fake clients. Only a future change to live model behavior requires a recorded evaluation.
- The feature-done checklist in `docs/checklist.md` is complete.

## 9. Workflow

1. Write or update the rule in `docs/qa/<feature>.md` (id, technique, cases).
2. Owner reviews the cases.
3. Write the tests, then the code (or adjust both together for small changes).
4. Mutation-check each new rule; record the result in the plan.
5. Run the commit checklist in `docs/checklist.md`; the pre-commit hook runs the automatable part.

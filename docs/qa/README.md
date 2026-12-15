# QA strategy

See the [v0.1 QA plan](workspace.md) for proposed changes. Label reading remains regression coverage only.

This folder is the test plan for the project. It says what "good enough to ship" means, which risks matter most, and how each one is tested. Tests are written from these documents, not the other way round.

- [Documentation checks](documentation.md) cover executable examples, entries and navigation.
- `README.md` (this file): goal, risks, test levels, techniques, entry and exit criteria, and the workflow.
- `<feature>.md`: one test plan per feature, listing every rule with the test that checks it.

## 1. Goal

**Every rule the product promises is enforced in code and checked by at least one test that fails when the rule is broken.**

In particular:

1. **No bad data is saved.** Every validation rule in a Pydantic schema is checked at the boundary values, and every rule the database repeats (CHECK, unique index, foreign key, cascade) is checked against the table directly, without the schema in front of it.
2. **AI only drafts.** Nothing the model returns is saved without the user confirming it; a missing or unreadable value becomes a problem for the user, never a guess.
3. **History does not change.** Editing a care plan never changes past logs.
4. **The database schema matches the models.** Migrations produce exactly the tables, CHECK constraints and indexes the models declare.
5. **No secrets in git.** API keys stay in the git-ignored `.env`.

"Checked" means proven by a targeted mutation: break the rule in the code, see the test fail, restore. A mutant that changes no behaviour is recorded as equivalent instead of being "fixed" with a test.

## 2. Scope

| In scope now | Out of scope for now (and when it comes in) |
|---|---|
| Backend: schemas, tables, conversions, API endpoints | Frontend and end-to-end flows |
| AI label reading against a fake Claude client | Load and performance testing (after deployment) |
| Draft validation with missing fields | Live label evaluation (deferred) |
| Migrations and the reference data (`taxa.json`) | Multi-user access. For planned owner checks see [W24](workspace.md). |

## 3. Risks

Ranked by how much harm they would do and how likely they are. Each feature plan lists its own risks under these headings.

| # | Risk | Harm | Main defence |
|---|---|---|---|
| R1 | Invalid data is saved (a fertilizer without NPK, a negative dose) | Wrong feeding advice later; data hard to clean up | Schema tests at boundaries + table tests for every CHECK |
| R2 | A rule exists in the schema but not in the database, or the other way round | Data written outside the API (migrations, scripts) breaks the rules | Table tests that bypass the schema; migration comparison test |
| R3 | The AI fills in a value the label does not show | The user trusts a made-up dose | Draft tests: check missing fields against the current draft contract |
| R4 | An update damages other rows (replacing one product's directions touches another's) | Silent data loss | "Keeps other rows" tests for every replace and delete |
| R5 | Migrations drift from the models | Production database differs from what tests use | `test_migrations_match_models*` |
| R6 | A secret is committed | Leaked API key, cost | Pre-commit hook (`docs/checklist.md`) |
| R7 | An external failure (model API down, refusal, cut-off answer) becomes a 500 or a wrong draft | Confusing errors, lost work | Reader and endpoint tests for each failure, mapped to 422 / 502 / 503 |
| R8 | Reference data is invalid or changes ids | Groups point at a genus that no longer exists | Taxa schema tests; startup validation; id stability (see `taxa.md`) |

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
| End to end | Main user flows through the UI | planned | full stack |

Each level checks what only it can: a table test proves the database rejects bad rows on its own, so it inserts rows directly instead of going through the schema; an API test proves the wiring, so it does not repeat every schema boundary.

## 5. Test design techniques

- **Boundary values:** for every limit, test just inside and just outside (e.g. NPK 0 and 100 accepted, -0.01 and 100.01 rejected; interval 1 day accepted, 0 rejected).
- **Equivalence classes:** one case per class of input that the code treats the same way (e.g. each `application` value; each unknown value class: wrong case, typo, empty).
- **Decision tables:** for rules that combine fields (e.g. `type` × `npk` present; `application` × `frequency`; `method` × components present).
- **Error guessing from the domain:** labels with ranges, fractions, several directions, units the app does not support.
- **Isolation:** every replace or delete has a test that another parent's rows are untouched.
- **Targeted mutation:** see the Goal; the result is recorded in the feature plan.

## 6. Conventions

- Test names state the behaviour, e.g. `test_fertilizer_without_npk_rejected`, not `test_product_3`.
- Shared fixtures are in `backend/tests/conftest.py`: `product` and `medium` (valid API data), `session` (in-memory database), `client` (API with `get_session` overridden).
- `pytest.mark.parametrize` for equivalence classes; each case gets a readable id.
- Unit tests never call the network or cost money; the eval is the only place the real model is called.

## 7. Requirement IDs and traceability

Each rule in a feature plan has an id (`PRD-12`, `GM-03`, ...) and names the tests that check it as `file::test`. A rule without a test is listed under **Gaps** in its plan, with a decision: test it now, or record why not.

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
- The full suite passes; for AI features, an eval run is recorded with its prompt version.
- The feature-done checklist in `docs/checklist.md` is complete.

## 9. Workflow

1. Write or update the rule in `docs/qa/<feature>.md` (id, technique, cases).
2. Owner reviews the cases.
3. Write the tests, then the code (or adjust both together for small changes).
4. Mutation-check each new rule; record the result in the plan.
5. Run the commit checklist in `docs/checklist.md`; the pre-commit hook runs the automatable part.

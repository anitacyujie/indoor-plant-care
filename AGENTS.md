# Indoor Plant Care

This portfolio project prioritizes practical daily use, test design and explainable engineering decisions. Follow docs/PRD.md for scope and GLOSSARY.md for domain terms.

## Working agreement

- Reply in Chinese. Keep code, identifiers, commit messages, and docs in English.
- Before any non-trivial change, propose the approach and wait for approval.
- After each change, explain what was done and why, including the engineering trade-offs.
- Keep changes small and focused; one logical change per commit.
- Update QA plans first. List new tests and their cases for owner review before committing.
- Tests are written from the QA plans in `docs/qa/` (strategy in `README.md`, one plan per feature). Before writing tests, add or update the rules in the feature's plan (id, technique, cases) for her review; record each mutation result there.
- Run `docs/checklist.md` before every commit and again when a feature is done, and report each item as ✓, ✗, or n/a. The pre-commit hook (`.githooks/pre-commit`, enabled with `git config core.hooksPath .githooks`) runs the automatable part; never bypass it with `--no-verify`.
- Never commit secrets. API keys and other config go in `.env` (git-ignored) and are read from environment variables. Keep a `.env.example` with placeholder values.
- Run tests from `backend/` with the virtual environment active: `python -m pytest -v`.

Use synthetic fixtures. Keep personal records, deployment identifiers and credentials out of source control. Read docs/architecture.md before changing module boundaries. Check README.md for implemented behavior.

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
- Taxa ids are never removed or renamed once released: records may refer to them and the database cannot enforce it (no foreign key). A renamed genus keeps its entry and gets the new name as an alias. Keep families and genera sorted by name.
- Deferred ideas: `docs/ideas.md`.

## Agent skills

### Issue tracker

Issues and specs are tracked in GitHub Issues.
See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default Matt Pocock triage labels.
See `docs/agents/triage-labels.md`.

### Domain docs

Single-context domain with a root glossary and ADRs.
See `docs/agents/domain.md`.

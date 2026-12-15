# Test plan: Core and migrations

Code: `backend/app/core/`, `backend/app/main.py`, `backend/migrations/`. Tests: `backend/tests/core/`, `backend/tests/test_main.py`, `backend/tests/test_migrations.py`. Design: [repository conventions](../../AGENTS.md#conventions).

## Goal

The shared building blocks every feature relies on behave exactly as the conventions say: datetimes are UTC, decimals are exact, foreign keys are enforced, unique-index conflicts become 409 and nothing else does, and the migrated database is identical to the models.

## Scope

In: shared column types, the database engine and session, router helpers, `/health`, migrations.
Out: each feature's own tables and rules (in the feature plans). `StrictModel` (unknown fields rejected) is checked in every feature plan, since each schema must use it.

## Risks

R2 schema and database disagree, R5 migrations drift from the models.

## Rules and tests

Files: **COL** `core/test_columns.py`, **DB** `core/test_database.py`, **API** `core/test_api.py`, **MAIN** `test_main.py`, **MIG** `test_migrations.py`.

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| CO-01 | `UtcDateTime` rejects naive datetimes and reads back in UTC | equivalence | naive; aware | COL::test_datetime_without_time_zone_is_rejected, COL::test_datetime_is_read_back_in_utc | pre-QA |
| CO-02 | `HundredthsDecimal` stores integer hundredths and reads back exactly | boundary | 0, 0.01, 0.25, 9, 15.9, 100 | COL::test_decimal_is_stored_as_integer_hundredths, COL::test_decimal_round_trips_exactly | pre-QA |
| CO-03 | `HundredthsDecimal` refuses floats and a third decimal place; accepts int and None | equivalence | float; 3 places; int; None | COL::test_decimal_rejects_float, COL::test_decimal_rejects_three_decimal_places, COL::test_decimal_accepts_int, COL::test_decimal_none_round_trips | pre-QA |
| CO-04 | Foreign keys are enforced on every connection (`create_db_engine`) | — | | COL::test_foreign_keys_are_enforced | pre-QA |
| CO-05 | `get_session` uses the app engine and ends the transaction when the request ends | — | | DB::test_get_session_uses_app_engine, DB::test_get_session_closes_session_when_request_ends | pre-QA |
| CO-06 | `commit_or_conflict` turns only the named unique index into 409; other integrity errors are re-raised (a 500: a bug, not a user error) | decision table | named index; another unique index; another integrity error | API::test_commit_or_conflict_turns_duplicate_into_409, API::test_commit_or_conflict_reraises_other_unique_index, API::test_commit_or_conflict_reraises_other_integrity_errors | ✓ 2026-12-10 |
| CO-07 | `get_or_404` returns 404 with a readable message | — | | covered through each feature's API tests (PRD-45, GM-36) | pre-QA |
| CO-08 | `/health` returns ok | — | | MAIN::test_health_returns_ok | pre-QA |
| CO-10 | Migrations produce the models' tables and columns | — | | MIG::test_migrations_match_models | pre-QA |
| CO-11 | Migrations produce the models' CHECK constraints and expression indexes (autogenerate misses both on SQLite) | — | | MIG::test_migrations_match_models_checks_and_indexes | pre-QA |
| CO-12 | Data migrations fill existing rows correctly | — | directions saved before `application` existed | MIG::test_existing_directions_are_filled_in | pre-QA |
| CO-13 | Downgrading to base removes every table | — | | MIG::test_downgrade_removes_all_tables | pre-QA |

## Gaps

Current infrastructure checks remain in force. For #6, run [W11](workspace.md) against a populated database and a fresh restore. Compare data and constraints directly. For #7 verify the old mandatory fertilizer NPK constraint is gone while partial NPK remains invalid. Both changes await implementation and mutation checks.

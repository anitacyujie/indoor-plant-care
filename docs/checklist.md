# Checklists

Two checklists: one before **every commit**, one when a **feature is done**. Claude runs the relevant one and reports each item as ✓, ✗, or n/a (with why) before asking to commit.

Items marked 🤖 are run automatically by the pre-commit hook (`backend/tools/precommit.py`); a commit that fails them is refused. Everything else is checked by hand.

## Setup (once per clone)

```bash
git config core.hooksPath .githooks
```

The hook uses the virtual environment's Python (`backend/.venv`), so create that first. Never bypass it with `git commit --no-verify`.

## Before every commit

**Scope**
- [ ] One logical change; the commit message says what and why.
- [ ] The approach was proposed and approved before a non-trivial change.

**Tests and QA**
- [ ] 🤖 The full test suite passes (`python -m pytest` in `backend/`).
- [ ] Every new or changed rule is in its feature plan (`docs/qa/<feature>.md`) with an id, technique, cases, and tests.
- [ ] Every new test is listed with its cases and was reviewed by the owner.
- [ ] Each new or changed rule was mutation-checked (break it, see its test fail, restore), and the result is recorded in the plan. Equivalent mutants are noted, not "fixed".
- [ ] Replacing or deleting rows: a test shows other parents' rows are untouched.

**Database** (if models changed)
- [ ] A migration was generated and reviewed by hand (autogenerate misses CHECK changes and expression indexes on SQLite).
- [ ] Every new CHECK guards nullable columns with `IS NOT NULL`.
- [ ] `alembic upgrade head` was run by hand on the dev database.

**Secrets and config**
- [ ] 🤖 No `.env` file (other than `.env.example`) and no database file is staged.
- [ ] 🤖 No API key in the staged changes.
- [ ] New settings are read from environment variables and have a placeholder in `backend/.env.example`.

**Docs**
- [ ] The feature doc (e.g. `docs/product.md`) matches the behaviour.
- [ ] CLAUDE.md "Current status" is updated if the change finished or changed something listed there.
- [ ] Deferred ideas went to `docs/ideas.md`.
- [ ] The owner got an explanation of what was done and why.

## When a feature is done

- [ ] Everything in "Before every commit".
- [ ] Every rule in `docs/qa/<feature>.md` has a passing test and a mutation result; the plan's exit criteria (`docs/qa/README.md` §8) are met.
- [ ] Gaps are closed, or each has a recorded decision (in the plan or `docs/ideas.md`).
- [ ] The feature doc is complete: shape, design decisions, tables, endpoints, open questions.
- [ ] README status and data model are updated.
- [ ] The feature works end to end in a running app (demoable), not only in tests.
- [ ] AI features: an eval run is recorded with prompt version, model, per-field accuracy, cost, and latency.
- [ ] CLAUDE.md "Current status" and "Next" are updated.

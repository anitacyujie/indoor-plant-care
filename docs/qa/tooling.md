# Test plan: Pre-commit checks

Code: `backend/tools/precommit.py`, `.githooks/pre-commit`. Tests: `backend/tests/tools/`. Checklist: [`docs/checklist.md`](../checklist.md).

## Goal

A commit that adds a `.env` file, a database file, or a key, or that breaks a test, is refused before it reaches git history; everything else commits without friction.

## Scope

In: the forbidden-file rule, the secret scan, the hook wiring.
Out: secrets that do not match a known pattern (e.g. a password typed into code). The scan is a safety net; the rule is still "config in `.env`".

## Risks

R6 a secret is committed; plus **false alarms** (a placeholder or a test blocks a clean commit, which tempts people to bypass the hook).

## Rules and tests

Files: **P** `test_precommit.py`.

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| PC-01 | `.env` and `.env.<anything>` are forbidden anywhere, except `.env.example` | equivalence | `.env` at root and in `backend/`, `.env.local`; `.env.example` | P::test_env_and_database_files_are_forbidden, P::test_other_files_are_allowed | ✓ 2026-12-10 |
| PC-02 | Database files (`.db`, `.sqlite`, `.sqlite3`) are forbidden | equivalence | each suffix; `database.py` allowed | P::test_env_and_database_files_are_forbidden, P::test_other_files_are_allowed | ✓ 2026-12-10 |
| PC-03 | An Anthropic key or a private key in an added line is reported with its file | equivalence | key; private key header; two files, key in the second | P::test_key_in_added_line_is_found_with_its_file, P::test_private_key_is_found, P::test_each_secret_is_reported_with_its_own_file | ✓ 2026-12-10 |
| PC-04 | The `.env.example` placeholder is not a secret (key pattern needs 20+ characters after `sk-ant-`) | boundary | `sk-ant-your-key-here` | P::test_placeholder_key_is_not_a_secret | ✓ 2026-12-10 |
| PC-05 | Only added lines are scanned: removing a key is fine | — | removed line; clean added line | P::test_removed_key_is_not_reported, P::test_clean_added_line_has_no_secrets | ✓ 2026-12-10 |

## Manual checks (when the hook or script changes)

Run in a throwaway clone with `core.hooksPath` set: a clean change commits; a staged `backend/.env`, a staged key, and a failing test are each refused with the matching `[FAIL]` line.

## Gaps

- The tests run on the working tree, not on the staged snapshot; unstaged changes can make the result differ from the commit. Accepted for now: commit with no unrelated unstaged changes (noted in the script).

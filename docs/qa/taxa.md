# Test plan: Taxa reference list

Code: `backend/app/taxa/`. Data: `backend/data/taxa.json`. Tests: `backend/tests/taxa/`. See [taxon ID conventions](../../AGENTS.md#conventions).

## Goal

The reference list the app starts with is always valid: every genus names a real family in the list and has a source, names follow botanical rules, ids are unique and stable, and a broken file stops the app at startup instead of failing on a user's request.

## Scope

In: the `TaxaList` schema, the loader, startup validation, and the real `taxa.json`.
Out: whether a genus really belongs to its family (checked by hand against GBIF when an entry is added, see Manual checks).

## Risks

R8 reference data is invalid or changes ids (dependent records would point at a missing genus).

## Rules and tests

Files: **S** `test_taxa.py` (schema rules on small lists), **F** `test_taxa_data.py` (the real file and startup).

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| TX-01 | A genus name is one capitalized word | equivalence | lower case, upper case, with a digit | S::test_genus_name_must_be_one_capitalized_word | pre-QA |
| TX-02 | A family name ends in `aceae`; a genus name is not accepted as a family | equivalence | `Arum`, `araceae`, `ARACEAE` | S::test_family_name_must_end_in_aceae, S::test_family_must_be_a_family_not_a_genus | pre-QA |
| TX-03 | An id is the lowercased name | — | genus; family | S::test_id_must_be_lowercased_name | pre-QA |
| TX-04 | Genus and family ids are unique together; genus names unique; source ids unique | — | | S::test_genus_and_family_ids_must_not_collide, S::test_duplicate_genus_rejected, S::test_duplicate_source_id_rejected | pre-QA |
| TX-05 | Every genus names a family in the list; every family has a genus | — | | S::test_unknown_family_rejected, S::test_family_without_genera_rejected | pre-QA |
| TX-06 | Every genus has at least one source, and each source id exists | — | | S::test_source_ids_required, S::test_unknown_source_id_rejected | pre-QA |
| TX-07 | A source URL is a valid http(s) URL | equivalence | not a URL, no scheme, empty | S::test_source_url_must_be_valid | pre-QA |
| TX-08 | A genus has common names in English and Chinese; a family needs Chinese, English optional | decision table | genus without en / zh; family without zh; family without en | S::test_genus_needs_common_name_in_each_language, S::test_family_needs_chinese_name, S::test_family_english_name_is_optional | pre-QA |
| TX-09 | Common names are not blank and unique per language, ignoring case; two genera may share one | equivalence | genus en / zh, family en / zh | S::test_blank_common_name_rejected, S::test_duplicate_common_name_rejected, S::test_same_common_name_in_two_genera_accepted | pre-QA |
| TX-10 | Aliases are genus names, unique, not the genus itself, and may equal another genus (Sansevieria → Dracaena) | equivalence | lower case, two words, empty | S::test_alias_must_be_a_genus_name, S::test_duplicate_alias_rejected, S::test_genus_cannot_be_its_own_alias, S::test_alias_may_be_another_genus_name | ✓ 2026-12-10 |
| TX-11 | Unknown fields rejected at every level; an empty list rejected | equivalence | top level, source, family, family names, genus, genus names | S::test_unknown_field_rejected, S::test_empty_list_rejected, S::test_valid_list_passes | pre-QA |
| TX-12 | The real file is valid | — | | F::test_taxa_file_is_valid, S::test_load_taxa_reads_file, S::test_load_taxa_rejects_invalid_file | pre-QA |
| TX-13 | Families and genera are sorted by name | — | each section | F::test_entries_are_sorted_by_name | pre-QA |
| TX-14 | The list is loaded once; the app checks it at startup and fails if it is invalid | — | | F::test_get_taxa_loads_once, F::test_app_starts_with_real_taxa, F::test_app_fails_at_startup_with_invalid_taxa | pre-QA |

## Manual checks (when adding or changing an entry)

- The genus's family matches GBIF.
- The genus comes from a listed houseplant source (e.g. an extension houseplant list), recorded in `source_ids`.
- A renamed genus keeps its entry and gets the new name as an alias.

## Gaps

- **TX-15: released ids are never removed or renamed** ([repository conventions](../../AGENTS.md#conventions)). Not tested: the database cannot enforce it (future records may store taxa ids without a foreign key), so a test is the only guard. Proposed: a test that every id in a committed snapshot of released ids (e.g. `backend/tests/taxa/released_ids.txt`) is still in `taxa.json`; adding ids is fine, removing one fails. Decision needed before future records may store taxa ids (roadmap step 2).

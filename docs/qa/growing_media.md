# Test plan: Growing media

Code: `backend/app/growing_media/`. Tests: `backend/tests/growing_media/`. A medium has a unique name, a growing method and components measured in parts.

## Goal

A saved growing medium always has components that fit its method, each component appears once (however an `other` name is spelled), the database refuses the same bad rows on its own, and replacing or deleting one medium never touches another.

## Scope

In: `MediumComponent`, `GrowingMediumCreate` / `GrowingMediumRead`, tables `growing_media` and `growing_medium_components`, conversion, the five `/growing-media` endpoints.
Out: refusing to delete a medium a pot uses (deferred, see Open); duplicate-medium warnings (deferred, `docs/ideas.md`).

## Risks

R1 invalid data saved, R2 schema and database disagree, R4 replacing components damages another medium.

## Rules and tests

Files: **MC** `test_medium_component_schema.py`, **S** `test_growing_medium_schema.py`, **T** `test_growing_medium_table.py`, **C** `test_growing_medium_conversion.py`, **A** `test_growing_media_api.py`.

### Components

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| GM-01 | A component is one of the 13 listed ids or `other` | equivalence | each listed id; unknown values | MC::test_each_listed_component_accepted, MC::test_unknown_component_rejected; S::test_invalid_component_rejected; T::test_each_listed_component_accepted, T::test_unknown_component_rejected | pre-QA |
| GM-02 | `other` needs a non-blank name; a listed id takes no name | decision table | other without / with blank / with name; listed with name | MC::test_other_requires_name, MC::test_other_rejects_blank_name, MC::test_other_with_name_accepted, MC::test_listed_component_rejects_name; T::test_other_needs_a_name, T::test_other_with_name_accepted, T::test_listed_component_cannot_have_a_name | pre-QA |
| GM-03 | `parts` is a required whole number ≥ 1 | boundary | 1 accepted; 0, negative, fraction, missing rejected | MC::test_parts_accepts_one, MC::test_parts_must_be_positive_whole_number, MC::test_parts_is_required; T::test_parts_must_be_positive | pre-QA |

### Medium

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| GM-10 | `name` and `method` are required; `name` is stripped and not blank | boundary | missing; `""`, `"   "`; padded | S::test_required_field_missing_rejected, S::test_name_rejects_blank, S::test_name_is_stripped; T::test_medium_required_column, T::test_medium_blank_name_rejected | pre-QA |
| GM-11 | `method` is `soil`, `semi_hydro`, or `hydro` | equivalence | each method; unknown values | S::test_each_method_accepted_with_components, S::test_unknown_method_rejected; T::test_each_method_accepted, T::test_unknown_method_rejected | pre-QA |
| GM-12 | `soil` and `semi_hydro` need at least one component; `hydro` may have none | decision table | method × components present | S::test_method_needs_a_component, S::test_hydro_may_have_no_components; C::test_hydro_without_components_round_trips; A::test_replace_can_switch_to_hydro_without_components | pre-QA |
| GM-13 | The table allows a medium without components (the rule spans rows, so it is the schema's) | — | | T::test_medium_without_components_allowed_in_database | pre-QA |
| GM-14 | Each listed component at most once per medium | — | duplicate listed id | S::test_duplicate_listed_component_rejected; T::test_duplicate_listed_component_rejected | pre-QA |
| GM-15 | `other` names are unique per medium, ignoring case, with spaces and hyphens as underscores | equivalence | same, other case, space vs. hyphen vs. underscore; different names allowed | S::test_duplicate_other_name_rejected, S::test_other_names_compared_with_spaces_and_hyphens_as_underscores, S::test_different_other_names_accepted; T::test_duplicate_other_name_rejected, T::test_several_other_components_accepted | pre-QA |
| GM-16 | An `other` name may not be a listed id (after the same normalizing) | equivalence | exact id, other case, space, hyphen | S::test_other_named_like_a_listed_component_rejected | ✓ 2026-12-10 |
| GM-17 | The same component or `other` name may appear in two media | isolation | | T::test_same_component_in_two_media_accepted, T::test_same_other_name_in_two_media_accepted | pre-QA |
| GM-18 | Medium name is unique, ignoring case; identical content under another name is allowed | equivalence | same name, other case | T::test_duplicate_medium_name_rejected, T::test_identical_media_with_different_names_allowed; A::test_duplicate_name_returns_409 | pre-QA |
| GM-19 | Unknown fields rejected; `notes` defaults to empty | equivalence | | S::test_unknown_field_rejected, S::test_notes_default_to_empty, S::test_valid_medium_passes | pre-QA |
| GM-20 | Every component column is required in the table | equivalence | each column null | T::test_component_required_column | pre-QA |

### Order, deletes, replaces, and the API

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| GM-30 | Components have no order of their own: read most parts first, then by name; input order does not matter | — | | T::test_components_are_read_most_parts_first_then_by_name; C::test_input_order_does_not_matter | pre-QA |
| GM-31 | Deleting a medium deletes its components; deleting a component keeps the medium; a component needs an existing medium | — | | T::test_deleting_medium_deletes_its_components, T::test_deleting_component_keeps_medium, T::test_unknown_medium_rejected | pre-QA |
| GM-32 | Replace swaps fields and components, also with the same components, and leaves other media alone | isolation | | C::test_fill_existing_medium_replaces_fields_and_components, C::test_fill_existing_medium_with_same_components, C::test_fill_existing_medium_keeps_other_media_components; A::test_replace_keeps_other_media_components | pre-QA |
| GM-33 | Round trip is lossless | — | | C::test_full_medium_round_trips, C::test_components_map_to_rows, C::test_read_includes_id_and_created_at; T::test_medium_round_trips | pre-QA |
| GM-34 | `POST` → 201; invalid → 422, nothing saved; duplicate → 409; a conflict does not break later requests | — | | A::test_create_returns_201_with_saved_medium, A::test_created_medium_can_be_read_back, A::test_invalid_medium_returns_422_and_saves_nothing, A::test_duplicate_name_returns_409, A::test_create_works_after_a_conflict | pre-QA |
| GM-35 | `GET /growing-media` sorted by name ignoring case, with components | — | | A::test_list_is_empty_at_first, A::test_list_is_sorted_by_name_ignoring_case, A::test_list_includes_components | pre-QA |
| GM-36 | Unknown id → 404; non-integer id → 422 | — | | A::test_get_unknown_medium_returns_404, A::test_get_with_non_integer_id_returns_422, A::test_replace_unknown_medium_returns_404, A::test_delete_unknown_medium_returns_404 | pre-QA |
| GM-37 | `PUT` keeps id and `created_at`; renaming into another medium → 409 and nothing changes; own name in another case is fine; invalid → 422 and nothing changes | decision table | | A::test_replace_returns_new_content_with_same_id_and_created_at, A::test_replaced_medium_is_read_back, A::test_replace_with_unchanged_content_succeeds, A::test_replace_with_own_name_in_different_case_succeeds, A::test_replace_into_another_media_name_returns_409_and_keeps_medium, A::test_replace_with_invalid_body_returns_422_and_keeps_medium | pre-QA |
| GM-38 | `DELETE` → 204 and removes only that medium | isolation | | A::test_delete_returns_204_and_removes_medium, A::test_delete_keeps_other_media | pre-QA |

## Open

- **Deleting a medium in use** is deferred. Review GM-39 when a pot can reference a medium. Keep the current unreferenced deletion tests.

## Gaps

None known.

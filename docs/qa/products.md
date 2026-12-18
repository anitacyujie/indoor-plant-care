# Test plan: Products

> v0.1 acceptance plan. Read the [current API](../product.md) for current schema details. Pending rows describe the target. Existing tests cover unchanged behavior only.

Feature doc: [`docs/product.md`](../product.md). Code: `backend/app/products/`. Tests: `backend/tests/products/`.

## Goal

Register a Product without transcribing a label. Validate supplied values and preserve historical formulations and unrelated data.

## Scope

In scope are [initial formulations](https://github.com/anitacyujie/indoor-plant-care/issues/6), [manual registration](https://github.com/anitacyujie/indoor-plant-care/issues/7) and catalogue regressions. See [Workspace](workspace.md) for version selection, presets, archival and care history.
Out: drafting a product from a photo (see [`label_reading.md`](label_reading.md)); NPK soft warnings (deferred, `docs/ideas.md`).

## Risks

R1 invalid data saved, R2 schema and database disagree, R4 replacing directions damages another product, R5 migration loss and R10 incorrect historical effects. See [README §3](README.md#3-risks).

## Rules and tests

Files: **S** `test_product_schema.py`, **T** `test_product_table.py`, **F** `test_formulation_table.py`, **D** `test_label_direction_table.py`, **C** `test_product_conversion.py`, **A** `test_products_api.py`, **M** `../test_migrations.py`.

### Product fields

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| PRD-01 | Require brand, name, role and physical form for new records. Personal dose is optional. | Equivalence | Omit or blank each required field. Save each role with only four fields and read back its initial formulation. | S::test_required_field_missing_rejected, S::test_physical_form_cannot_be_null; A::test_minimal_product_created_for_each_role; mobile B::test_mobile_register_product, B::test_mobile_product_needs_required_fields ([T05](workspace.md#t05-test-design)); personal dose pending T13 | ✓ 2026-12-17 |
| PRD-02 | `brand` and `name` are stripped and may not be blank | boundary | `""`, `"   "`, padded text | S::test_required_text_rejects_blank, S::test_text_is_stripped; T::test_blank_text_rejected | pre-QA |
| PRD-03 | Role and physical form are independent. Retire the combined `type` field for new entry. | Migration matrix | Map `liquid_fertilizer` to `fertilizer` and `liquid`, `soluble_powder` to `fertilizer` and `soluble_powder`, `additive` to `supplement` with unknown (NULL) form. An additive with NPK keeps it on its formulation. Storage accepts `liquid`, `soluble_powder`, `granules` and NULL and rejects other forms. Role and form live on the product. Only legacy records can lack form; T05 enforces this through the API. From T05 the write API takes role and form as given and rejects `type` (S::test_type_field_rejected, S::test_role_accepts_each_value, S::test_unknown_role_rejected, S::test_form_accepts_each_value, S::test_unknown_form_rejected, A::test_minimal_product_created_for_each_role). Verify liquid supplements separately. | M::test_upgrade_maps_type_to_role_and_form, M::test_upgrade_and_restore; T::test_role_accepts_each_value, T::test_unknown_role_rejected, T::test_form_accepts_each_value_and_null, T::test_unknown_form_rejected. Liquid supplements pending W12 | ✓ 2026-12-16; write shape ✓ 2026-12-17; W12 — |
| PRD-04 | Unknown fields are rejected at every level; a complete valid product passes | equivalence | top level, `npk`, direction (an old field name), frequency | S::test_unknown_field_rejected, S::test_valid_product_passes | pre-QA |
| PRD-05 | `notes` defaults to empty | — | omitted | S::test_notes_default_to_empty | pre-QA |
| PRD-06 | Brand + name + physical form is unique, ignoring case of brand and name; any one may repeat ([ADR 0006](../adr/0006-physical-form-in-product-identity.md)). An unknown form conflicts with any form of the same brand and name. | decision table | Existing pair cases. Same brand and name with two known forms accepted. API: a known form beside an unknown-form namesake (inserted directly, since from T05 the API writes only known forms) is 409 with nothing saved. Storage: two unknown forms rejected by the index; unknown plus liquid inserted directly is accepted (characterization: this cross-row rule belongs to the API, like PRD-32). Mutations: drop the API check; drop `coalesce` from the index. | T::test_duplicate_brand_name_and_form_rejected, T::test_same_brand_or_name_alone_accepted, T::test_same_brand_and_name_in_two_forms_accepted, T::test_two_unknown_forms_rejected, T::test_unknown_and_known_form_accepted_in_database; A::test_duplicate_brand_and_name_returns_409, A::test_unknown_form_conflicts_with_known_form, A::test_same_brand_and_name_in_two_forms_created | pre-QA; form cases ✓ 2026-12-16 |

### NPK

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| PRD-10 | NPK is optional for both roles. | Decision table | For each role accept absent or complete valid NPK through HTTP and storage. Reject partial data. Check PRD-11 through PRD-15 when supplied. | S::test_npk_optional_for_each_role; A::test_minimal_product_created_for_each_role, A::test_invalid_product_returns_422_and_saves_nothing, A::test_complete_minimal_product_later | ✓ 2026-12-17 |
| PRD-11 | Each of N, P, K is 0 to 100 | boundary | 0, 100 accepted; -0.01, 100.01 rejected; for each of n, p, k | S::test_npk_accepts_range_boundaries, S::test_npk_rejects_out_of_range; F::test_npk_range_boundaries_accepted, F::test_npk_out_of_range_rejected | pre-QA |
| PRD-12 | At most 2 decimal places, kept exactly, returned as a JSON number | boundary | 2 places accepted, 3 rejected; 0.2 stays 0.2; number not string | S::test_npk_accepts_two_decimal_places, S::test_npk_rejects_three_decimal_places, S::test_npk_keeps_values_exact, S::test_npk_rejects_non_number; C::test_npk_is_a_json_number | pre-QA |
| PRD-13 | The NPK total is not checked (P and K may be oxides) | error guessing | total over 100 | S::test_npk_total_over_100_accepted | pre-QA |
| PRD-14 | When NPK is supplied, `basis` is required and is `oxide` or `elemental` | equivalence | each value, missing, unknown | S::test_npk_accepts_each_basis, S::test_npk_basis_is_required, S::test_npk_rejects_unknown_basis; F::test_unknown_basis_rejected | pre-QA |
| PRD-15 | In the table NPK is all four columns or none | decision table | each column null alone | F::test_npk_is_all_or_none | pre-QA |
| PRD-16 | NPK maps to four columns and back; can be removed on replace | — | | C::test_npk_maps_to_four_columns, C::test_fill_existing_product_can_remove_npk; A::test_replace_can_remove_npk | pre-QA |

### Label directions

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| PRD-20 | Directions are optional for both roles. | Boundary | Accept omitted and empty lists. Validate every supplied direction. A malformed item rejects the whole write. | S::test_label_directions_optional; A::test_minimal_product_created_for_each_role, A::test_malformed_direction_rejects_whole_write | ✓ 2026-12-17 |
| PRD-21 | `application` is required and one of `soil`, `hydroponic`, `foliar` | equivalence | each value; `Soil`, `drench`, null | S::test_application_accepts_each_value, S::test_application_is_required, S::test_unknown_application_rejected; D::test_application_accepts_each_value, D::test_unknown_application_rejected | pre-QA |
| PRD-22 | `amount` and `water_volume` are positive | boundary | 0, -1 rejected; small positive accepted | S::test_amount_must_be_positive, S::test_small_positive_amount_accepted; D::test_amount_must_be_positive | pre-QA |
| PRD-23 | Accept the [manual units](../product.md#1-shape-api) for each field. See [D06](documentation.md#checks). | equivalence | each supported unit, unknown units and `ml` as a water unit | S::test_amount_unit_accepts_each_unit, S::test_water_unit_accepts_each_unit, S::test_unknown_unit_rejected; D::test_unknown_unit_rejected | pre-QA |
| PRD-24 | Frequency `kind` is `interval`, `every_watering`, or `as_needed` | equivalence | each kind; `monthly`, `Interval`, null | S::test_kind_is_required, S::test_unknown_kind_rejected, S::test_as_needed_accepted; D::test_invalid_frequency_rejected, D::test_as_needed_accepted | pre-QA |
| PRD-25 | `interval` needs whole days ≥ 1; other kinds take no days | boundary | 1 accepted; 0, -1, 1.5, missing rejected; days on other kinds rejected | S::test_interval_accepts_one_day, S::test_interval_rejects_bad_days, S::test_interval_requires_days, S::test_every_watering_rejects_days, S::test_as_needed_rejects_days; D::test_interval_accepts_one_day, D::test_invalid_frequency_rejected | pre-QA |
| PRD-26 | A `foliar` direction cannot be `every_watering` | decision table | foliar × each kind | S::test_foliar_every_watering_rejected, S::test_foliar_as_needed_accepted; D::test_foliar_every_watering_rejected | ✓ 2026-12-10 |
| PRD-27 | Within one formulation and application, multiple directions require distinct trimmed, case-insensitive `use` names. | Decision table | Allow an unnamed single direction. Reject missing or duplicate names within the same application and version. Allow reuse across applications and sibling versions. | D::test_same_use_in_other_formulation_accepted, D::test_duplicate_use_in_formulation_rejected (storage, T04); HTTP sibling cases pending W29 | storage ✓ 2026-12-16; W29 — |
| PRD-28 | `use` may not be blank | boundary | `""`, `"   "` | S::test_use_rejects_blank; D::test_blank_use_rejected | pre-QA |
| PRD-29 | `details` defaults to empty and is never null | — | omitted; null in table | S::test_details_default_to_empty; D::test_details_default_to_empty, D::test_details_cannot_be_null | pre-QA |
| PRD-30 | Direction positions are nonnegative and unique within each formulation version. | Boundary | Reject -1 and duplicate positions in one version. Accept position 0 in both siblings. Read back each version in its own order. | D::test_same_position_in_other_formulation_accepted, D::test_duplicate_position_rejected, D::test_negative_position_rejected (storage, T04); HTTP sibling cases pending W29 | storage ✓ 2026-12-16; W29 — |
| PRD-31 | The parent key, position, application, amount and water volume with their units, and frequency kind are required | equivalence | each listed column null | D::test_required_column | pre-QA |
| PRD-32 | The table allows several unnamed directions (the rule is the schema's: it spans rows) | — | | D::test_several_unnamed_directions_allowed_in_database | pre-QA |

### Deletes, replaces, and the API

PRD-40–47 exercise existing catalogue operations on unreferenced fixtures. In-use versions follow W03, W18 and W19. Archival must preserve historical snapshots. A basic edit must not clear NPK or directions.

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| PRD-40 | Deleting a product deletes its formulations and their directions; deleting a formulation deletes its directions and keeps the product; deleting a direction keeps its formulation | — | D::test_deleting_product_deletes_its_formulations_and_directions, D::test_deleting_formulation_deletes_its_directions, D::test_deleting_formulation_keeps_product, D::test_deleting_direction_keeps_formulation, D::test_removing_direction_from_list_deletes_it, D::test_unknown_formulation_rejected; F::test_unknown_product_rejected | cascades ✓ 2026-12-16 |
| PRD-41 | Replace swaps all fields and directions, even with the same or swapped uses, and leaves other products' directions alone | isolation | same directions, swapped uses, other product present | C::test_fill_existing_product_replaces_fields_and_directions, C::test_fill_existing_product_with_same_directions, C::test_fill_existing_product_with_swapped_uses; A::test_replace_keeps_other_products_directions, A::test_replace_keeps_formulation_id | pre-QA; formulation ID ✓ 2026-12-16 |
| PRD-42 | Round trip: API shape → rows → API shape is lossless | — | full product, supplement without NPK, each frequency kind, application, details | C::test_full_product_round_trips, C::test_supplement_without_npk_round_trips, C::test_frequency_maps_to_kind_and_days, C::test_as_needed_maps_to_kind_without_days, C::test_application_maps_to_its_column, C::test_details_map_to_their_column, C::test_read_includes_id_and_created_at; T::test_valid_product_round_trips; D::test_both_frequency_kinds_round_trip, C::test_read_lists_formulations_in_id_order; F::test_valid_formulation_round_trips | pre-QA; read shape ✓ 2026-12-16 |
| PRD-43 | `POST` returns 201 with the saved product; invalid → 422 and nothing saved; duplicate → 409; a conflict does not break later requests | — | | A::test_create_returns_201_with_saved_product, A::test_created_product_can_be_read_back, A::test_invalid_product_returns_422_and_saves_nothing, A::test_duplicate_brand_and_name_returns_409, A::test_create_works_after_a_conflict | pre-QA |
| PRD-44 | `GET /products` is sorted by brand, then name, ignoring case, and includes directions. From T04, ties sort by form id with unknown last, and directions appear under each product's formulations. | — | empty; mixed case; T04: same brand and name in `liquid`, `granules`, `soluble_powder` (other case) and unknown form, inserted directly | A::test_list_is_empty_at_first, A::test_list_is_sorted_by_brand_then_name_ignoring_case, A::test_list_includes_label_directions, A::test_list_ties_sort_by_form_unknown_last | pre-QA; ties ✓ 2026-12-16 |
| PRD-45 | `GET`, `PUT`, `DELETE` on an unknown id → 404; a non-integer id → 422 | — | | A::test_get_unknown_product_returns_404, A::test_get_with_non_integer_id_returns_422, A::test_replace_unknown_product_returns_404, A::test_delete_unknown_product_returns_404 | pre-QA |
| PRD-46 | `PUT` keeps id and `created_at`; renaming into another product → 409 and nothing changes; own name in another case is fine; invalid body → 422 and nothing changes. From T04, the form can change to fill in or correct it; a change that collides under PRD-06 → 409 and nothing changes. | decision table | Fill in the form of a migrated supplement (the role stays supplement; from T05 `physical_form` is required, so it cannot stay unknown); change into a colliding known form; rename onto an unknown-form namesake | A::test_replace_returns_new_content_with_same_id_and_created_at, A::test_replaced_product_is_read_back, A::test_replace_with_unchanged_content_succeeds, A::test_replace_with_own_name_in_different_case_succeeds, A::test_replace_into_another_products_name_returns_409_and_keeps_product, A::test_replace_with_invalid_body_returns_422_and_keeps_product, A::test_replace_can_fill_in_form, A::test_replace_legacy_product_requires_form, A::test_replace_into_colliding_form_returns_409_and_keeps_product, A::test_replace_with_several_formulations_returns_409_and_keeps_them, A::test_replace_product_without_formulation_creates_one | pre-QA; form cases ✓ 2026-12-16 |
| PRD-47 | `DELETE` returns 204 and removes only that product | isolation | | A::test_delete_returns_204_and_removes_product, A::test_delete_keeps_other_products | pre-QA; formulation rows ✓ 2026-12-16 |
| PRD-48 | `PUT` must state `npk` and `label_directions` (`null` and `[]` allowed); omitting either → 422 and nothing changes. `POST` may omit both. | equivalence | omit each on a product with label data; explicit `null` and `[]` | A::test_replace_requires_npk_and_directions, A::test_replace_can_clear_npk_and_directions_explicitly, A::test_complete_minimal_product_later | ✓ 2026-12-17 |

## Gaps

T04 moves the direction foreign key, order and uniqueness constraints to formulations. T08 verifies PRD-27 and PRD-30 across siblings in W29. Existing product-level assertions cannot prove version isolation. Retain their single-version cases and verify both the API and storage constraints.

Keep label values, order and round trips in PRD-16 and PRD-40–47 when adapting fixtures to their new owner. Restrict cascade tests to unreferenced products. Verify attempted history loss separately in W03.

T04 ([#6](https://github.com/anitacyujie/indoor-plant-care/issues/6)) covered PRD-03, PRD-06, PRD-44, PRD-46 and W11; see the [T04 test design](workspace.md#t04-test-design). `test_fertilizer_without_npk_rejected` was retired: role and NPK sit in different tables, so only the API requires NPK for fertilizers until T05. Editing a product with several formulations moves to T08. T05 ([#7](https://github.com/anitacyujie/indoor-plant-care/issues/7)) covered PRD-01, PRD-03 new entry, PRD-10, PRD-20 and PRD-48 through the API; see the [T05 test design](workspace.md#t05-test-design). The mobile sheet covers W01 and W02; the personal dose waits for T13. Label drafts keep their own copy of the shape from before T05 while scanning is deferred, so their [warnings](label_reading.md) are unchanged.

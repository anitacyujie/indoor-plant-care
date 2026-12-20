# Workspace v0.1 QA plan

Draft for owner review. The Stories column refers to the numbered stories in [Spec #2](https://github.com/anitacyujie/indoor-plant-care/issues/2). Use that specification and the owning ticket for v0.1 acceptance. Existing product tests document the shipping API until the corresponding change lands. The T02 rows distinguish verified catalogue behavior from planned extensions. [Requirements](../PRD.md#v01-workflow) and [product acceptance rules](products.md). See the T02 results below for implemented coverage. Other tests remain proposed.

When implementing W01, replace invalid API fixtures that rely on absent NPK or empty directions with malformed supplied data, such as partial NPK. Keep rollback coverage.

## T02 owner review

Owner-approved cases for [T02](https://github.com/anitacyujie/indoor-plant-care/issues/4), story 43. Use a synthetic catalogue, an isolated database, controlled time and locally signed Cloudflare Access assertions. The private installation accepts one configured Google account. No live provider, private identifiers or paid calls. Paths below are relative to `backend/tests/`.

| Rule and test | Technique and expected result |
|---|---|
| W24 · `test_access.py::test_owner_catalogue_access` | Through same-origin HTTP, use a valid owner assertion to sign in at `POST /session`. Expect a Secure, HttpOnly, SameSite cookie. With both credentials, create, list, read, replace and delete a product and a growing medium. Verify values and unaffected records through owner reads. No public signup. |
| W24 · `test_access.py::test_denied_catalogue_access` | Across all ten operations, use existing IDs and valid bodies. Deny anonymous, expired and unrelated sessions. Pair a valid cookie with missing, forged, expired, wrong-issuer, wrong-audience or other-account assertions. Deny a valid assertion alone on data routes. Return no private data and verify no changes through a fresh authorized read. |
| W24 · `test_access.py::test_private_sign_in_restrictions` | Reject those invalid assertions at sign-in too. Missing trust configuration, unavailable verification keys and direct requests with only identity headers grant no access. Reject cross-site sign-in, writes and logout, leaving records and session state intact. |
| W24 · `test_access.py::test_session_expiry` | Reopen just before the fixed 30-day limit. Deny at and after the limit even after recent use. An expired assertion blocks access immediately. Fresh sign-in recovers the same IDs and values. |
| W24 · `test_access.py::test_sign_out_and_replay` | `POST /logout` revokes the session before success, clears the cookie and initiates Access logout. Immediately retry with the old cookie and a still-valid assertion, then with the old assertion alone at sign-in. Neither restores access. Fresh authentication recovers the saved catalogue. |
| W27 · `label_reading/test_private_reader.py::test_reader_isolation` | Submit a valid photo to `POST /products/draft` anonymously and as owner. Expect denial and zero external reader calls in both cases. Keep the isolated fake-client success and no-save controls. |
| W28 · `test_mobile.py::test_mobile_collection_states` | In a mobile browser open `/`, choose Google via a simulated provider, inspect both catalogues and reopen while signed in. Distinguish signed out or expired, successful empty, populated and load failure. Retry restores data. After logout, Back reveals no private content. No demo marker. |

Keep catalogue regressions with an authenticated fixture. HTTP checks cannot prove browser history behavior. The simulated journey cannot verify live Google or Access configuration. Extend coverage to pots in T03, care in T06, demo isolation in T20 and file, export and restore operations when available.

Targeted mutations caught on 2026-12-16 in isolated copies, followed by clean controls.

- W24 owner access caught a missing HttpOnly flag. Sign-in rejected removed signature, issuer, audience, token type, expiry and owner checks. The denial matrix caught each unguarded router, a missing subject check and cross-site writes.
- W24 expiry caught an inclusive deadline. Replay caught skipped revocation and acceptance of an old assertion separately.
- W27 caught a reconnected reader. W28 caught reporting failure as empty and omitting the Access logout redirect.

**Owner-approved review follow-up.** Isolated mutations and clean controls verified on 2026-12-16.

- W24 · `test_access.py::test_sign_out_and_replay` — With controlled time, reject an assertion issued at exactly 30 seconds after logout and accept one issued at 31 seconds. Never restore the revoked cookie. ✓ 2026-12-16. Caught acceptance at exactly 30 seconds. The original implementation passed.
- W24 · `test_access.py::test_session_expiry` — Start a second session later. After the first expires, sign in again and read the original catalogue with the still-valid second cookie. ✓ 2026-12-16. Both expiry cases caught cleanup that deleted sessions a day early. Both passed with the original cleanup.
- W28 · `test_mobile.py::test_sign_out_during_load` — Fail the first request after successful sign-in and keep sign-out available. Retry, hold the second response and sign out. Deliver it late while logout is pending. Private content must stay hidden. ✓ Caught a hidden sign-out button and a stale response restoring the catalogue separately.
- W28 · `test_mobile.py::test_mobile_collection_states` — If a new assertion is too early, explain how to obtain a fresh one and offer an explicit Access restart. Verify recovery with an eligible assertion. Render the legacy additive role as Supplement without changing stored data. ✓ Caught removal of the restart action and the legacy display name separately.

## T03 test design

Owner-approved on 2026-12-16 for [T03](https://github.com/anitacyujie/indoor-plant-care/issues/5), stories 1–4 and 44. Owner decisions: one `POST /pots` creates 1 to 200 pots from `{"request_id", "names"}`; `GET /pots` lists them in creation order with null watering, feed and supplement dates; the mobile view adds pots through one sheet with "One pot" and "Paste list" tabs ([prototype verdict](https://github.com/anitacyujie/indoor-plant-care/issues/5#issuecomment-7787584603)). Names are trimmed and must have 1 to 30 characters. Same setup as T02: synthetic pots, an isolated database, controlled time and locally signed assertions. Paths are relative to `backend/tests/`.

| Rule and test | Technique and expected result |
|---|---|
| W25 · `pots/test_pots.py::test_name_only_pots` | Equivalence. Create `["Fern", "Fern"]`, then `["Fern"]` in a second request. Expect 201 with three distinct IDs, each named Fern with null watering, feed and supplement dates. `GET /pots` returns the same three. The care-independence case moves to T06. |
| W31 · `pots/test_pots.py::test_pot_name_bounds_accepted`, `_rejected`, `_in_database` | Boundary. After trimming, accept 1 and 30 characters, including 30 Chinese characters. Reject empty, spaces only and 31 characters with 422. Store `"  Fern  "` as `Fern`. The database CHECK rejects 31 characters and untrimmed names inserted directly. |
| W31 · `pots/test_pots.py::test_batch_size_bounds_accepted`, `_rejected` | Boundary. Accept 1 and 200 names. Reject 0 and 201 with 422 and create nothing. |
| W31 · `pots/test_pots.py::test_invalid_name_rejects_request`, `test_unknown_field_rejects_request` | Negative. Send four names whose third is 31 characters, then separately blank. Expect 422 locating index 2. The pot count and existing pots stay unchanged. Reject an unknown field. |
| W32 · `pots/test_pots.py::test_create_replay`, `test_create_needs_request_id` | State transition. Create `["A", "A", "B"]` with request ID R. Repeating the identical request returns the same IDs and creates nothing. R with different names or order returns 409 and creates nothing. A new request ID with the same names creates three more pots. Reject a missing or malformed request ID. |
| W09 · `pots/test_pots.py::test_list_order` | Ordering. With no pots expect `[]`. Create `["C", "A", "B"]`, then `["A"]`. Expect C, A, B, A in creation order, identical on a second read and storage restart. A later pot is appended. |
| W24 · `test_access.py::test_denied_catalogue_access` and `test_sign_out_and_replay` | Add `GET /pots` and `POST /pots` to the denial matrix and cross-site checks. No pots are returned or created. After logout and replay, fresh sign-in reads the same pot IDs and names. |
| W28, W09, W31 · `test_mobile.py::test_mobile_pots` | Mobile journey. Show the empty pot state only after a successful empty response. Add one pot with Enter and another with the save button: each time the field clears and keeps focus, and the pot appears at the end with unknown dates. Paste text with blank lines, padded names and a repeat: the check shows the count and `Fern ×2`, and confirming creates them. Paste a 31-character third line after a blank second line: the error names line 3, nothing is created and no confirm button appears. Open a pot, close it and keep the visible row. Reload keeps order. Load failure offers retry. |
| W32 · `test_mobile.py::test_lost_create_response` | Retry. The gateway drops the first successful `POST /pots` response. The sheet shows the paste as not confirmed and keeps it read-only, so a changed list cannot be sent as a new request. Retrying sends the same request ID. Exactly one set of pots exists. |

Targeted mutations of the API rules on 2026-12-16, each in a temporary copy, restored and followed by a clean run:

- W31 caught a 31-character limit, removed trimming, a 31-character or untrimmed database CHECK, a 201-name limit, an empty list, invalid names skipped instead of rejected (also caught by `test_invalid_name_rejects_request` alone) and a non-strict body.
- W32 caught a removed replay lookup, an ignored fingerprint and replayed pots in reverse order.
- W09 caught newest-first order. Removing `ORDER BY id` survived: equivalent on SQLite, which returns this table in insertion order. The clause keeps creation order explicit.
- W24 caught mounting the pots router without the owner session: 13 denial, cross-site and replay cases failed. The pot cases passed when first written because the router was mounted behind the session from its first commit.
- Mobile, on 2026-12-16: W31 caught an uncleared field, lost focus after tapping save, hidden repeats, line numbers that skip blank lines and a confirm button despite problems. W28 caught a failed load shown as empty. W32 caught a new request ID on retry and an editable list after a lost response. W09 caught newest-first tiles; W25 caught hidden unknown dates. Two survivors exposed weak cases: focus was only checked after Enter, which never moves focus, and the long line had no blank line before it. Both cases were strengthened and the mutants are now caught. Restoring tile focus after closing the detail and de-duplicating replayed pots changed nothing (the browser restores focus on closing a modal; a lost response is never shown, so a replay cannot repeat pots), so both were removed as dead code.
- `test_mobile_pots` and `test_lost_create_response` were written against an implementation that already included the retry lock, so the second passed when first written; the mutations above show both fail when the behavior breaks.
- `test_invalid_name_rejects_request` and `test_unknown_field_rejects_request` passed when first written because the name and size limits already rejected the whole body; the mutations above show they fail when that behavior breaks.

**Owner-approved review follow-up, 2026-12-16.** Code review at `b43a9f3` found these gaps; each case below was approved before it was written.

| Rule and test | Technique and expected result |
|---|---|
| W32 · `pots/test_pots.py::test_concurrent_replay` | Race. A competing identical request commits between the lookup and the insert. Both answers are 201 with the same IDs and one set of pots exists. A competing request with other names under the same ID still returns 409. |
| W32 · `test_mobile.py::test_lost_single_save_blocks_paste` | State transition. After a lost single-pot response, creating from the Paste list tab sends nothing and asks to finish the pending save. Retrying the single pot succeeds; then the paste works. The server holds exactly those pots. |
| W32 · `test_mobile.py::test_double_submit_creates_once` | Retry. While a response is delayed, press Enter twice for one pot, and press Check and the create button again for a paste. Each name is created once. |
| W31 · `test_mobile.py::test_server_rejection_names_line` | Negative. A third line holding only `\x85` (whitespace to the server, not to JavaScript's `trim`) is skipped like a blank line, because the page now trims the server's whitespace set. When the server rejects list position 1 of `Hoya`, blank, `Fern` (a gateway answers 422), the error names line 3 and nothing is shown as created. |
| W28 · `test_mobile.py::test_late_create_after_sign_out` | Sequence. Sign out while a creation response is pending. The late response never shows pots. |
| W31 · `test_mobile.py::test_mobile_pots` (extended) | `Ivy`, U+2028, `Jade` creates two pots (browsers turn a lone `\r` in a text box into `\n`, so it cannot be pasted). Success shows "Saved"; a lost response shows "Pending confirmation". |
| W31 · `pots/test_pots.py::test_pot_name_bounds_in_database` (extended), `test_pot_name_inner_space_in_database` | Boundary, from PR #28 review on 2026-12-16. The database CHECK trims the same Unicode whitespace as the API: it rejects a leading tab, a trailing newline, a leading no-break space and a trailing ideographic space, and still accepts `Fe rn`. |

Mutations of the PR #28 whitespace fix on 2026-12-16: the database tests caught a CHECK back to `trim(name)`, U+3000 missing from the whitespace set and a CHECK that also refuses inner spaces; `test_migrations_match_models_checks_and_indexes` caught a model changed without its migration.

Mutations of the review fixes on 2026-12-16: the race test caught a lost race answered as a conflict and a race replay that skips the fingerprint. The mobile tests caught a paste that ignores a pending single save, enabled buttons during a request, JavaScript's `trim` instead of the server's whitespace set, unmapped 422 positions, a create button offered after a server rejection, a late reply shown after sign-out, U+2028 not splitting lines, a missing "Saved" note and the old "Not confirmed" wording. A `busy` check in the submit handlers survived: a disabled submit button already stops Enter from submitting, so the check was removed as dead code.

Line numbers in mobile errors count the pasted text as shown, including skipped blank lines. The server reports list positions; the page maps them back. HTTP checks cannot prove scroll position or focus; the mobile journey covers those. Archiving, renaming and deleting pots are outside T03.

## T04 test design

Owner-approved on 2026-12-16 for [T04](https://github.com/anitacyujie/indoor-plant-care/issues/6), stories 8 and 9. Design decisions: [ADR 0006](../adr/0006-physical-form-in-product-identity.md), PRD-03, PRD-06, PRD-44, PRD-46 and W11. Migration fixtures are synthetic and written with direct SQL at revision `f757cc6cc581`. Expected values are written by hand from the fixture, not computed by the code under test. Paths are relative to `backend/tests/`; **T** is `products/test_product_table.py`, **F** the new `products/test_formulation_table.py`, **D** `products/test_label_direction_table.py`, **C** `products/test_product_conversion.py`, **A** `products/test_products_api.py`.

Owner decisions on 2026-12-16:

- Q1. `PUT` keeps the product's formulation ID and replaces its NPK and directions in place, because care events will refer to formulations from T11.
- Q2. Downgrade refuses before changing anything whenever the old schema cannot hold the data: more than one formulation for a product, a role and form with no legacy type (`granules`, a supplement with a form, a fertilizer without one), or one brand and name in two forms. Refusing only several formulations would let the others fail halfway or lose the form.
- Q3. Editing a product that has several formulations through the T04 write API is outside T04 and moves to T08. `GET` lists formulations in ID order.

| Rule and test | Technique and expected result |
|---|---|
| W11, PRD-03 · `test_migrations.py::test_upgrade_maps_type_to_role_and_form` | Migration matrix. `liquid_fertilizer` becomes `fertilizer` and `liquid`, `soluble_powder` becomes `fertilizer` and `soluble_powder`, `additive` becomes `supplement` with NULL form. An additive with NPK keeps it on its formulation; one without NPK gets a formulation with NULL NPK. |
| W11 · `test_migrations.py::test_upgrade_and_restore` | Comparison. The W11 fixture, snapshotted table by table. After upgrade: product IDs, brand, name, notes and `created_at` unchanged; exactly one formulation per product with distinct new IDs; direction IDs, positions and every other direction column unchanged, each pointing to its product's formulation; pots, pot creations, growing media, components and owner sessions identical. Through the application on the upgraded file, `GET /products` and `GET /products/{id}` return role, form, notes and one formulation with NPK, basis and directions in label order, equal to the hand-written expected JSON. A copy made with the SQLite backup API into a new empty file passes the same reads and comparisons. |
| W11 · `test_migrations.py::test_downgrade_restores_original_rows` | Round trip. Upgrade the fixture, then downgrade to `f757cc6cc581`. Every table equals the original snapshot, including `type` and directions keyed by product with their original IDs. CHECK constraints and indexes equal those of a database built directly at `f757cc6cc581`. |
| W11 · `test_migrations.py::test_downgrade_refuses_unrestorable_data` | Decision table (Q2). After upgrade insert directly, one per case: a second formulation; a `granules` fertilizer; a liquid supplement; a fertilizer without form; one brand and name as `liquid` and `soluble_powder`. Each downgrade raises naming the cause. The revision stays at head and every row is unchanged. |
| #6 AC4 · `test_migrations.py` existing four tests | Retain unchanged. `test_migrations_match_models` and `test_migrations_match_models_checks_and_indexes` verify the migrated constraints and the `coalesce` index against the models. |
| PRD-03 · T::`test_role_accepts_each_value`, `test_unknown_role_rejected`, `test_form_accepts_each_value_and_null`, `test_unknown_form_rejected` | Equivalence. Accept `fertilizer` and `supplement`; reject `additive`. Accept `liquid`, `soluble_powder`, `granules` and NULL; reject `slow_release` and `Liquid`. Replaces `test_unknown_type_rejected`. |
| PRD-06 · T::`test_duplicate_brand_name_and_form_rejected`, `test_same_brand_and_name_in_two_forms_accepted`, `test_two_unknown_forms_rejected`, `test_unknown_and_known_form_accepted_in_database` | Decision table. Same brand, name and form, also with brand or name in another case, rejected. `liquid` and `soluble_powder` accepted. Two NULL forms rejected by the index. NULL and `liquid` accepted (characterization: the cross-row rule belongs to the API, like PRD-32). Replaces `test_duplicate_brand_and_name_rejected`; retain `test_same_brand_or_name_alone_accepted`. |
| PRD-11, PRD-14, PRD-15 · F::`test_npk_is_all_or_none`, `test_unknown_basis_rejected`, `test_npk_out_of_range_rejected`, `test_npk_range_boundaries_accepted`, `test_formulation_without_npk_accepted`, `test_unknown_product_rejected` | Move the product table's NPK cases unchanged to the formulation table. A formulation for a missing product is rejected. Replaces `test_additive_without_npk_accepted`. Retire `test_fertilizer_without_npk_rejected`: role and NPK now sit in different tables, so a CHECK cannot see both. The API still requires NPK for fertilizers until T05. |
| PRD-27, PRD-30 · D::`test_same_position_in_other_formulation_accepted`, `test_same_use_in_other_formulation_accepted` | Isolation, storage only. Two formulations of one product (inserted directly) each accept position 0 and a soil direction named Maintenance. Duplicates within one formulation stay rejected by the retained tests. Replaces the `_on_other_product_` pair; HTTP sibling cases stay in W29 (T08). |
| PRD-40 · D::`test_deleting_product_deletes_its_formulations_and_directions`, `test_deleting_formulation_deletes_its_directions`, `test_deleting_formulation_keeps_product`, `test_unknown_formulation_rejected` | Cascade. Parent to child only, other products' rows untouched. Replaces `test_deleting_product_deletes_its_directions` and `test_unknown_product_rejected`. The remaining direction cases are retained on a formulation fixture. |
| PRD-03, PRD-42 · C::`test_type_maps_to_role_and_form`, `test_read_lists_formulations_in_id_order` | Equivalence. Each write `type` reads back as its role and form, without `type`, top-level NPK or directions. Two formulations inserted directly read back in ID order (Q3). The existing round-trip cases are retained with the nested read shape. |
| PRD-44 · A::`test_list_ties_sort_by_form_unknown_last` | Ordering. Insert directly `Acme`/`Grow` as `liquid`, `granules` and unknown, and `acme`/`grow` as `soluble_powder`. Expect `granules`, `liquid`, `soluble_powder`, unknown. Retain the existing sort cases; `test_list_includes_label_directions` reads them under the formulation. |
| PRD-06 · A::`test_unknown_form_conflicts_with_known_form`, `test_same_brand_and_name_in_two_forms_created` | Decision table. `additive` then `liquid_fertilizer` with the same brand and name in another case, and the reverse order: 409, nothing saved. Two `additive` writes: 409 through the index. `liquid_fertilizer` and `soluble_powder`: both 201. Retain `test_duplicate_brand_and_name_returns_409`. |
| PRD-46 · A::`test_replace_can_fill_in_form`, `test_replace_into_colliding_form_returns_409_and_keeps_product`, `test_replace_unknown_form_product_with_itself_succeeds` | Decision table. In T04 the write API changes form only through `type`, so `additive` to `liquid_fertilizer` fills in the form and makes the role fertilizer; filling in a supplement's form waits for T05. Collisions: changing a `soluble_powder` product to the `liquid` form of its namesake, and renaming a `liquid` product onto an unknown-form product: 409 and both products unchanged. An unknown-form product replaced unchanged, or with `liquid_fertilizer`, succeeds: the check excludes the product itself. |
| PRD-16, PRD-41 · A::`test_replace_keeps_formulation_id` | State (Q1). `PUT` returns the same formulation ID with the new NPK and directions. Retain `test_replace_keeps_other_products_directions`. |
| PRD-47 · A::`test_delete_returns_204_and_removes_product` (extended) | Its formulation and directions are gone. Retain `test_delete_keeps_other_products`. |
| PRD-43, PRD-45, PRD-46 · existing API tests | Retain every case; replace expected bodies with the nested read shape. |
| W28 · `test_mobile.py::test_mobile_collection_states` (extended) | Mobile. Check the supplement by `role` instead of `type`. The fertilizer row shows `Fertilizer · liquid`; the unknown-form supplement shows `Supplement` with no `null` or `undefined`. |

Label drafts keep the write shape with `type` until T05, so the label reading tests are retained unchanged.

Planned mutations: a swapped type mapping; a dropped NPK copy for additives; a formulation per direction instead of per product; regenerated direction IDs; a downgrade that skips each refusal; `coalesce` removed from the index; the API unknown-form check removed or not excluding the product itself; nulls sorted first; form left out of the sort; `PUT` creating a new formulation; `catalogue.html` still reading `type`.

Targeted mutations of the storage slice on 2026-12-16, each in a temporary copy, restored and followed by a clean run:

- W11 caught a swapped liquid and soluble-powder mapping, an additive mapped to `liquid` and additives losing their NPK.
- PRD-03 caught removing the role CHECK, removing the form CHECK and a form CHECK that refuses NULL.
- PRD-06 caught `coalesce` dropped from the index and the form dropped from the index.
- PRD-27 and PRD-30 caught positions unique across the table and uses unique across formulations.
- PRD-40 caught the cascade removed from product to formulation and from formulation to direction.

Targeted mutations of the read-shape slice on 2026-12-16:

- W11 caught a formulation per direction, regenerated direction IDs, directions joined to the wrong formulation, notes not copied and `created_at` reset. `test_upgrade_and_restore` passed when first written, because the migration it checks landed in the storage slice; these mutations show it fails when the upgrade breaks.
- PRD-42 caught formulations read newest first and a form never read.
- W28 caught the catalogue page still reading `type` and printing an unknown form.

Targeted mutations of the downgrade slice on 2026-12-16:

- W11 refusals caught each of the three checks disabled, the `IS NOT NULL` guard removed from the form check (which first hid a fertilizer without form) and a refusal run after the first change.
- W11 round trip caught liquid and powder swapped, regenerated direction IDs, changed NPK, the brand and name index left out and a weaker CHECK restored.
- `test_downgrade_restores_original_rows` passed when first written, because the restore already served `test_downgrade_removes_all_tables`; the mutations above show it fails when the restore breaks. A failure after the copies start rolls back every change but leaves the empty table created just before (checked by hand on 2026-12-16), so the refusals run before anything is created.

Targeted mutations of the API slice on 2026-12-16:

- PRD-06 caught the API check removed, run only for a new unknown form, and comparing brand without ignoring case. `test_same_brand_and_name_in_two_forms_created` and the two-unknown case passed when first written: the index from the storage slice already decided them.
- PRD-46 caught the check not excluding the product itself and `PUT` skipping the check. The PUT form tests passed when first written, because the check and the `type` mapping were already in place; these mutations show they fail when it breaks. Excluding the product itself matters only when the new form is known: an unknown form only looks for known ones.
- Q1 caught `PUT` creating a new formulation. PRD-44 caught unknown forms sorted first and the form left out of the sort. PRD-03 caught `additive` written as `liquid`.
- An unknown form beside a known one still gets past a direct database write and two concurrent API requests; a single grower does not send those, and ADR 0006 accepts it.

**Owner-approved review follow-up, 2026-12-17.** Code review at `ab96368` (Standards and Spec) found two data-loss paths reachable through direct writes; each case below was approved before it was written.

| Rule and test | Technique and expected result |
|---|---|
| Q3, PRD-46 · A::`test_replace_with_several_formulations_returns_409_and_keeps_them` | State. Insert a second formulation with one direction directly. `PUT` returns 409 naming several formulations, and both formulations read back unchanged. Before the fix it rewrote the first and deleted the second's directions. The direction delete now names the one formulation. |
| W11, Q2 · M::`test_downgrade_refuses_unrestorable_data` (extended) | Decision table. A product without formulation (the copy's join dropped it silently) and a fertilizer formulation without NPK (it failed partway on `fertilizer_has_npk`, leaving `products_old`) are refused up front, changing nothing. |

A PR review then found that the several-formulations fix turned `PUT` on a product without formulation (left by a direct write) into a 500; A::`test_replace_product_without_formulation_creates_one` failed first, and `PUT` again writes its initial formulation.

Mutations of the review fixes on 2026-12-17: the tests caught the direction delete skipped, `PUT` without the refusal, a refusal only from three formulations, a refusal of every product, each new downgrade check disabled and the NPK check applied to supplements too (caught by the round trip, whose fixture has a supplement without NPK). Not fixed, by decision: commit history (the QA traces of the storage and read-shape slices landed with the API slice), the restored copy's `owner_sessions` compared after sign-in, and ASCII-only case folding ([idea](../ideas.md#case-insensitive-names-beyond-ascii)).

## T05 test design

Owner-approved on 2026-12-17. Covers [T05](https://github.com/anitacyujie/indoor-plant-care/issues/7), stories 8 and 9: W01, W02, the T05 part of W11 and the rules PRD-01, PRD-03, PRD-10, PRD-20 and PRD-48 in [products](products.md). Synthetic products only, an isolated database and the simulated Access gateway for the browser. File letters as in the [products plan](products.md#rules-and-tests); **X** is `label_reading/test_label_drafts.py`, **B** `test_mobile.py`. Paths are relative to `backend/tests/`.

Owner decisions on 2026-12-17:

- Q4. `role` and `physical_form` replace `type` in `POST` and `PUT /products`. Both are required and `physical_form` cannot be null through the API. Only migrated records lack a form; a `PUT` on one must supply a form, which fills it in.
- Q5. `POST` may omit `npk` and `label_directions` (none and `[]`). `PUT` stays a full replacement and must state both, with `null` and `[]` allowed. Omitting either returns 422 and changes nothing, so a client that forgets a field cannot clear label data. The mobile basic edit sends the stored values back.
- Q6. Label scanning is deferred, so T05 neither changes nor tests drafts. Drafts keep their own copy of the T04 write shape (with `type`), so they behave as before and the existing label reading tests run unchanged as regressions.

| Rule and test | Technique and expected result |
|---|---|
| PRD-01, W01 · S::`test_required_field_missing_rejected` (cases changed), S::`test_physical_form_cannot_be_null` | Equivalence. Omitting brand, name, role or physical form is rejected; `physical_form: null` is rejected. Blank brand and name stay covered by S::`test_required_text_rejects_blank`. `label_directions` leaves the missing-field cases (PRD-20). |
| PRD-03 · S::`test_role_accepts_each_value`, `test_unknown_role_rejected`, `test_form_accepts_each_value`, `test_unknown_form_rejected`, `test_type_field_rejected` | Equivalence. Accept `fertilizer` and `supplement`, `liquid`, `soluble_powder` and `granules`. Reject `additive`, `Fertilizer`, `slow_release` and `Liquid`. A body that still sends `type` is rejected as an unknown field. Replaces S::`test_unknown_type_rejected`. |
| PRD-01, PRD-10, PRD-20, W01, W11 · A::`test_minimal_product_created_for_each_role` | Equivalence, each role and each form at least once: fertilizer `granules`, supplement `liquid`, supplement `soluble_powder`. A body with only the four fields returns 201. `GET /products/{id}` returns notes `""` and one formulation with `npk` null and `label_directions` `[]`. Role and form read back as given, replacing C::`test_type_maps_to_role_and_form`. Storage all-or-none NPK stays with F::`test_npk_is_all_or_none`. |
| PRD-10 · S::`test_npk_optional_for_each_role` | Decision table, role × NPK. For both roles absent and complete NPK are accepted. Partial NPK (no `k`; no `basis`) is rejected. Replaces S::`test_fertilizer_without_npk_rejected`, `test_additive_without_npk_accepted` and `test_additive_with_npk_accepted`. |
| PRD-10, PRD-43 · A::`test_invalid_product_returns_422_and_saves_nothing` (case changed) | Negative. Partial NPK (no `k`) instead of absent NPK. 422 and the list stays empty. |
| PRD-20 · S::`test_label_directions_optional` | Boundary. Omitted becomes `[]`; `[]` is accepted. Replaces S::`test_label_directions_cannot_be_empty`. |
| PRD-20 · A::`test_malformed_direction_rejects_whole_write` | Negative. `POST` with two directions, the second with amount 0: 422, nothing saved. `PUT` with the same list on an existing product: 422, the product reads back unchanged. Replaces the empty-list body of A::`test_replace_with_invalid_body_returns_422_and_keeps_product`. |
| PRD-48, Q5 · A::`test_replace_requires_npk_and_directions`, `test_replace_can_clear_npk_and_directions_explicitly` | Equivalence. On a product with NPK and directions, `PUT` without `npk`, then without `label_directions`: each 422, the product reads back unchanged. `PUT` with `npk: null` and `[]`: 200, both cleared. |
| W02 · A::`test_complete_minimal_product_later` | Sequence. Create a minimal product and a second complete one. `PUT` complete NPK, basis and two directions: 200, same product and formulation IDs. `PUT` partial NPK: 422, unchanged. `PUT` with new notes and the stored NPK and directions sent back: NPK, basis and directions identical. The second product is unchanged after every step. |
| PRD-46 · A::`test_replace_can_fill_in_form` (rewritten), A::`test_replace_legacy_product_requires_form` | Decision table. Insert a supplement without form directly. `PUT` as supplement `liquid`: 200, role stays supplement (the case that waited for T05). `PUT` without `physical_form`: 422, unchanged. Replaces A::`test_replace_unknown_form_product_with_itself_succeeds`: filling in the form must not collide with the product itself. |
| PRD-06, PRD-46 · A::`test_unknown_form_conflicts_with_known_form`, A::`test_replace_into_colliding_form_returns_409_and_keeps_product` (rewritten) | Decision table. The unknown-form namesake is inserted directly, since the API can no longer create one. `POST` or rename onto it with a known form: 409, nothing changes. Retire the API cases that create an unknown form (unknown after known, two unknown); the index case stays in T::`test_two_unknown_forms_rejected`. |
| W01 · B::`test_mobile_register_product`, `test_mobile_product_needs_required_fields`, `test_mobile_product_double_tap_saves_once` | Mobile journey. Add product from the Products section. The sheet has brand, name, role, physical form and notes: no NPK or direction inputs and no NPK prompt. Saving with a required field empty (a blank brand counts) names the fields and sends nothing. Register a liquid supplement: shown as `Acme · Supplement · liquid`, and through the API `npk` null and `[]`. A double tap while the reply is held sends one request. |
| W02 · B::`test_mobile_basic_edit_keeps_label_data`, `test_mobile_legacy_product_needs_form` | Regression. Seed through the API a fertilizer with NPK, two directions and a second product. Edit the name and notes on the phone. Through the API the name and notes changed; NPK, basis, directions and formulation ID are identical; the second product is unchanged. A supplement without form (inserted directly) opens with no form chosen and cannot be saved until one is chosen. |
| W01 · B::`test_mobile_product_rejection` | Negative. Register a duplicate brand, name and form: 409 shows "Not saved" with the reason and keeps the input; the list and the API are unchanged. Rename a product onto another on the phone: the real 409 is shown the same way and both products are unchanged. Owner decision 2026-12-17: a real refusal instead of a gateway-made 422, so no reply is invented. |

**API results, 2026-12-17.** Built test-first with the tdd skill, one behavior at a time, after a first pass that wrote all tests before the code was set aside. Owner decisions at the start: test at the HTTP API and the schema; drop the planned direct storage check from the minimal case (a side channel; F::`test_npk_is_all_or_none` covers storage) and the planned conversion test (the API case shows role and form written as given).

- Red, then green: switching the fixture to role and form (422, `type` missing); the drafts losing the direction-use rule when they got their own copy of the old shape (2 label reading tests); the role × NPK table (`[absent-fertilizer]`, NPK still required); optional directions (missing, then too short); `PUT` without `npk` or `label_directions` (200, cleared silently).
- Green on first run, because an earlier step's types already enforced them: the role and form value cases, `test_physical_form_cannot_be_null`, `test_type_field_rejected`, the minimal and malformed-direction API cases, the W02 sequence, the rewritten unknown-form cases and `test_replace_legacy_product_requires_form`. The mutations below show each fails when its rule breaks.
- Retained tests changed: C::`test_additive_without_npk_round_trips` is now `test_supplement_without_npk_round_trips` with a known form; the invalid bodies of the 422 tests use partial NPK; the remove-NPK tests send `npk: null`. Retired: C::`test_type_maps_to_role_and_form`, A::`test_replace_unknown_form_product_with_itself_succeeds` (now part of `test_replace_can_fill_in_form`). The label reading tests pass unchanged.

Ten targeted mutations, each restored. Nine were caught:

- PRD-03: `type` ignored instead of rejected (S::`test_type_field_rejected`); a fixed role written; the form not written.
- PRD-10: NPK required again for fertilizers (the minimal, decision-table and W02 cases). PRD-20: `min_length=1` restored on directions.
- PRD-48: `PUT` taking `ProductCreate`, so omitted fields default (both `test_replace_requires_npk_and_directions` cases).
- PRD-01: `physical_form` nullable on write.
- PRD-06, PRD-46: the unknown-form check removed (create and rename cases); the check counting the product itself (A::`test_replace_can_fill_in_form`).
- Equivalent: removing the check's branch for a new product of unknown form. The API always writes a known form, so the branch was dead code; the review removed it.

**Mobile results, 2026-12-17.** Built test-first with the tdd skill at the browser seam, results checked through the API. Red, then green: no Add product button; no status for missing fields; save not disabled during a held reply; no reason after a 409; a product row that did not open. Green on first run: no label inputs on the sheet (nothing had added them), the legacy form case and the refused rename (the earlier steps already handled them). Eleven targeted mutations, each restored, were all caught: the edit sending no NPK or directions, an NPK input on the sheet, the required-field check skipped, an untrimmed brand, save left enabled, a rejection closing the sheet, notes not sent, an edit creating a product, an edit form not prefilled, a legacy product defaulting to liquid and the list not updated after an edit.

Owner decision 2026-12-17, closing that gap: W09 · B::`test_mobile_product_lost_reply`. Boundary between a confirmed rejection and an unknown outcome. The gateway saves the product, then drops the reply. The sheet says "Not confirmed. Reload to check whether it was saved." and never "Not saved"; through the API the product exists once. A refusal with a status keeps "Not saved". Red first (the sheet said "Not saved"), then green by reusing the pots' `unconfirmed` rule (no status, or 500 and above). Mutations caught: the unknown-outcome branch removed (this test) and every failure reported as unconfirmed (`test_mobile_product_rejection`).

Personal doses on this sheet arrive with T13 ([#15](https://github.com/anitacyujie/indoor-plant-care/issues/15)); several formulations with T08.

## T06 test design

Owner-approved on 2026-12-17. Covers [T06](https://github.com/anitacyujie/indoor-plant-care/issues/8), the date display in [#27](https://github.com/anitacyujie/indoor-plant-care/issues/27) and the [single-pot decisions](../PRD.md#t06-single-pot-watering). Use synthetic pots, controlled browser and server clocks, an isolated SQLite database and a gateway that can delay or drop replies. API cases live in `backend/tests/pots/test_pots.py`, browser cases in `backend/tests/test_mobile.py` and migration checks in `backend/tests/test_migrations.py`. Stale and history undo cases span both API and browser tests.

| Rule and test | Technique and expected result | Mutation to try |
|---|---|---|
| W06, W25 · test_water_target | Equivalence. Create two Ferns. Water the second twice on one day with distinct IDs. Reload and verify two operations with one event each, no product or dose, only its water date changed. Compare both timelines and all six dates. | Select by name or merge same-day events. |
| W09, W17 · test_mobile_water | Mobile journey. Open and close detail on a scrolled list. Tap the drop without opening a form. Delay A, double tap A and save B first. Expect one write each, independent locks, unchanged order and scroll. Verify Today, Yesterday, 3 days ago and Unknown against API fields for all three dates, including after reload. | Lock every row or hard-code a date. |
| W07 · test_water_replay | Race. Race identical requests, then replay after a version change. Expect the original IDs and one write. Reject changed time or target under the same key without mutation. Reject missing or malformed keys. | Check freshness before replay or ignore changed payload. |
| W09 · test_water_timeout | State transition. Drop a committed reply and separately lose a request before commit. Pending confirmation waits for another tap, which repeats the exact key, target, version and time. Expect Saved and one event. Reload while pending reads server truth with no automatic submission or browser storage. | Regenerate the key or time, or retry on load. |
| W07, W09 · test_stale_water | Two clients. Save on one, then submit an old version on the other. Expect conflict, Not saved, refreshed date and no extra event. Only a deliberate tap with a new ID can save again. Force rollback after event insertion and verify no partial operation, event or version update. | Skip the version check or commit early. |
| W26 · test_water_calendar | Boundary. Tap at 23:59 and commit at 00:01 on the same UTC date. Compare separate UTC values and the local occurrence day. Check both DST transitions, a different device zone and a configured workspace zone. | Group by UTC or entry time. |
| W33 · test_water_history_pages | Boundary. Seed days 0, 29, 30, 59, 100 and two events on day 101. Expect pages of 2, 2 and 3 with remaining counts 5, 3 and 0. Check descending local times, no duplicates, collapse, an empty recent window and a pot with no history. | Include day 30 initially or stop at an empty window. |
| W34 · test_water_shortcut | Timer. Delay confirmation by three seconds. Two staggered saves each get five full seconds from Saved. At 4.999 seconds undo without a prompt. At five seconds the other button waters again. Reload clears shortcuts. | Start at tap or share a timer. |
| W34, W30 · test_water_history_undo | Sequence. Cancel then confirm undo on an older expanded entry. Preserve later watering and unrelated pots. Reverse the latest and finally the only entry, checking prior date then Unknown after reload. Retain the operation trail, exclude reversed entries from history, counts and recovery. A second undo has no further effect. | Reverse the newest operation regardless of target or mark it deleted. |
| W34 · test_undo_failure | Fault injection. Reject undo explicitly, then drop replies with and without commit. Distinguish failure from unknown outcome. No automatic retry or retained undo. Refresh and allow confirmed history undo only for the surviving event. | Assume success on timeout. |
| W07, W24 · test_water_access | Access matrix. Deny anonymous, expired, signed-out and unrelated callers for history, write, replay and undo. Deny wrong-origin writes. Verify no disclosure or state change. | Resolve replay before authorization. |
| W35 · test_care_migration | Storage. Upgrade a populated T03 fixture, compare existing data, verify empty history and one Alembic head. Check schema parity, foreign keys, unique operation keys and one event per operation per pot through direct writes. Downgrade a disposable copy and compare original data. | Remove a uniqueness constraint. |

**2026-12-17 results** — All T06 cases passed. The following 16 targeted mutations failed their named tests in disposable copies. None survived.

- W06/W25 caught a summary counting other pots. W09/W17 caught ignoring the feed field. The browser gateway supplies synthetic feed and supplement dates until product care ships.
- W07 caught ignoring changed payloads and checking version before replay. W07/W09 caught bypassing freshness, committing before event insertion and skipping the stale row refresh. W09 caught generating a fresh attempt on retry.
- W26 caught using UTC for local dates. W33 caught including day 30. W34 caught a 4.5 second timer, skipping menu confirmation and reporting success on a lost undo response. The confirmation case now asserts the dialog count directly. W30/W34 caught including reversed events.
- W07/W24 caught removing owner enforcement (the protected router passed on first run). W35 caught removing the operation and pot uniqueness constraint.
- Ran the mobile journey against loopback Uvicorn with synthetic Access and migrated SQLite. Reload showed the watering and then Unknown after confirmed undo. Live Access remains outside this fixture.

Review follow-up, 2026-12-17 (same seams and rules):

- W07/W26, `test_water_replay` and `test_water_invalid`: parameterize conflicting content and missing or malformed UUIDs. Reject a naive occurrence, negative or string version, or dose. W35, `test_care_migration`: isolate bad references, duplicate targets and negative versions with readable IDs.
- W09, `test_mobile_water`: a late history reply cannot overwrite a reopened detail. W09, `test_water_timeout`: denial on retry cannot resolve a lost first reply. W34, `test_water_history_undo`: reversing an older entry preserves the newer shortcut. W26, `test_water_calendar`: a page left open across midnight refreshes the relative dates.

**Review mutation results, 2026-12-17** — All 12 additional mutants were caught. W07/W26 detected a default string key, naive time, negative version, coerced string version and ignored dose. W35 detected relaxing the version CHECK and removing each foreign key independently. W09 caught discarding an ambiguous write after a denied retry and accepting an old response after reopening history. W34 caught clearing the newer shortcut on an unrelated undo. W26 caught removing the open-page calendar check.

**Merge with T04, 2026-12-17.** T04 and T06 both added a migration on `f757cc6cc581`, which left two Alembic heads. `d921e7f62545` now revises `da20c71e45fc`, so T06 upgrades a T04 database. The T04 migration tests stop at `da20c71e45fc` instead of `head`, because `pots.version` from T06 changed their unrelated-table snapshot and a failed T04 downgrade now starts above T04. Mutation: restoring the old parent failed `test_care_migration` on its one-head check, along with four other migration tests.

T06 covers standalone water only. Keep the batch, correction, product and deletion cases in their owning tickets.

## T07 test design

### T07a: record care for a set of pots

Owner-approved on 2026-12-19. Covers [T07a](https://github.com/anitacyujie/indoor-plant-care/issues/37), a prefactor under the [batch watering decisions](../PRD.md#t07-batch-watering) with no visible change. All T06 cases above must pass unchanged. Service cases live in `backend/tests/care/test_care.py` (in-memory database) and the endpoint case in `backend/tests/pots/test_pots.py`.

| Rule and test | Technique and expected result | Mutation to try |
|---|---|---|
| W07 · test_batch_replay_ignores_order | State transition. Record pots A and B at version 0. Expect one event per pot sharing the key, the confirm time and one entry time, and both last watered dates at that time while pot C stays unknown. Then resend the same key, time and targets in reverse order. The versions are now stale. Expect the original events, still two events and both versions at 1. | Give only the first pot the confirm time, compare targets as an ordered list, or check versions before the replay. |
| W07 · test_batch_replay_conflict | Decision table. Under the same key change one item: drop a pot, add a pot, swap a pot, change one version, change the time. Each is a conflict that leaves events and versions unchanged. | Accept a subset, ignore versions or ignore the time. |
| W07 · test_stale_batch_writes_nothing | Atomicity. The second of two pots is stale. Expect a stale result with no operation, no event and the first pot's version unchanged. | Count any updated pot as success, or commit before checking every pot. |
| W07 · test_water_refuses_batch_operation | Equivalence. Record pots 1 and 2 through the shared code, then send that key to the single-pot endpoint for a member (pot 1) and a non-member (pot 3) with the same version and time. Expect 409, no new event and unchanged versions, never a server error. | Read the earlier event with `.one()`. |

**2026-12-19 results** — All T07a and T06 cases passed (full suite 751). The first service case failed before the change because `record` took one pot. The conflict and stale cases passed on first run, since keeping the T06 replay test green already needed the set comparison, so the following 8 targeted mutations in disposable copies show their worth. None survived.

- Comparing targets as an ordered list failed the order case. Checking versions before the replay failed the order case, every conflict case and the T06 replay cases.
- Accepting a subset failed drop-pot and the member endpoint case. Ignoring versions or the time failed the matching conflict case and the T06 replay case.
- Counting any updated pot as success, or committing before the check, failed the stale batch case. The early commit also failed `test_stale_water`.
- Restoring the T06 `.one()` lookup failed both endpoint cases with a server error, which reproduces the bug this ticket removes.
- Owner review added event content and last watered dates to the order case. Giving later pots the entry time instead of the confirm time failed its event assertion before the replay step. The dates follow from the events, so no separate mutant changes them alone.

## Risks

- High (R1, R4, R5, R10, R12). Missing or misassigned history after retries, corrections or migration. Compare complete fixtures and unrelated records.
- High (R9, R14). Live label calls or access to private data in the wrong installation. Use isolated fake clients and test anonymous access.
- Medium (R11). Lost input and unstable rows interrupt mobile care. Exercise both entry points and recovery.

## Gaps

The T02 cases above cover only the private catalogue. Implement each with its owning v0.1 ticket after case review. Replace each proposed name with a file and test identifier when the test lands. Record a dated mutation result before closing that rule. A dash means pending.

| ID | Stories | Technique | Cases and expected result | Proposed test | Mutation |
|---|---|---|---|---|---|
| W01 | 8 | Equivalence partitions | On mobile verify no NPK inputs or missing-NPK prompt. Personal dose is optional. For each role supply brand, name, role and form. Omit NPK and omit directions or send []. Both create and read back. Missing or blank required fields fail. Malformed supplied directions still fail. | [T05 cases](#t05-test-design) | ✓ 2026-12-17 API, mobile |
| W02 | 9 | Regression | After minimal creation, add complete NPK, basis and directions. Reject partial values. Update an unrelated field without losing prior directions. For full replacement send the existing directions. Verify a basic edit preserves existing NPK. Check a second product stays intact. | [T05 cases](#t05-test-design) | ✓ 2026-12-17 API, mobile |
| W03 | 26 | State transition | Archive latest eligible product. Exclude it from defaults and picker. Reject stale daily selection. Keep prior snapshots. | test_archive_product | — |
| W04 | 8, 10 | Decision table | Require product for feed and supplement, allow plain water. Reject missing products even when backdating. Historical import is outside v0.1. | test_product_requirement | — |
| W05 | 16, 17, 18 | Boundary and snapshot | Label 5, default 3, actual 2 ml/L. Next default remains 3. Later edits preserve 2. Reject missing actual dose for new product use, including backdated entries. Accept plain water without dose. | test_dose_snapshot | — |
| W06 | 19, 20, 21 | Decision table | Plain water changes watering only. Feed in water changes watering and feed in one event. Fertilizer alone changes feed only. Silica in water changes watering and supplement while preserving feed. Backdating preserves newer dates. | test_event_effects | — |
| W07 | 28, 29 | State transition | Lose the first successful response. Replay the same workspace ID, request key and payload with now-stale versions. Return the original result and event IDs before freshness checks. Verify one event per pot. Reject changed payload with the same key. An independent workspace cannot retrieve the result. For a new request a stale second pot rolls back the first. | test_batch_atomicity | — |
| W08 | 2, 24 | Sequence | Two same-name pots. Undo first batch after a later action. Later action survives. | test_targeted_undo | — |
| W09 | 3, 5, 6, 27, 29 | Mobile journey | Open all active pots in stable order without a group. Search, select matches only, remove one, cancel, retry, open detail, return. Lose a successful response. Show pending confirmation and retry unchanged with the original ID. Verify one save. Separately trigger a confirmed stale rejection. Show an unsaved error and retain dose, note, occurrence time and selection. Resolve the conflict and retry successfully once. Search, selection, visible row and scroll remain stable. | test_mobile_list | — |
| W10 | 30 | Isolation | Run the W24 access matrix across installations. Check independent credentials, sessions, storage and backups. Record care in the synthetic demo. Reset synthetic demo and verify independent fixture unchanged. | test_workspace_isolation | — |
| W11 | 8, 9 | Migration | Build a synthetic fixture at revision `f757cc6cc581` with direct SQL, shaped after real catalogue patterns but with invented brands and names and no personal doses: a liquid fertilizer with decimal NPK and soil, hydroponic and foliar directions, two of them hydroponic with distinct uses; an additive with NPK; an additive without NPK and with notes; a soluble powder with empty notes and no directions; a Chinese brand and name; unrelated pots and growing media. Upgrade using the PRD-03 mapping. Read back through the application one initial formulation per product holding NPK, basis and ordered directions, with notes, role and form on the product. Compare original product and direction IDs, notes, NPK values and basis, ordered directions and unrelated records. Back up the upgraded file with the SQLite backup API into a fresh empty file (test helper, not a product feature) and compare again. Downgrade restores the original rows; downgrade refuses when any product has more than one formulation. Archive dates and personal doses do not exist until T15 and T09; check that they start empty there. After minimal registration lands, verify optional versus partial NPK in storage. | test_migrations.py::test_upgrade_maps_type_to_role_and_form, test_upgrade_and_restore, test_downgrade_restores_original_rows, test_downgrade_refuses_unrestorable_data | ✓ 2026-12-16 (archive dates and personal doses pending T15, T09; NPK cases ✓ 2026-12-17 in T05 by F::test_npk_is_all_or_none and A::test_minimal_product_created_for_each_role) |
| W12 | 10 | Decision table | Liquid and powdered supplements both leave last feed unchanged. A liquid fertilizer updates feed. | test_role_effects | — |
| W13 | 11 | Sequence | Same formula twice keeps one version. Different formula creates a second version under the same product. Old history survives. | test_formulation_history | — |
| W14 | 13 | Equivalence | Create two named doses without a label direction. Choose one and override for a single use. Neither preset changes. | test_named_doses | — |
| W15 | 22, 23, 32 | Sequence | Block mixed doses in one submission without writing any events. Confirm two separate batches with different doses. On a fresh fixture apply the same product, formulation and dose to ten pots. Correct one note and time without changing the batch link. Remove one mistaken event. Nine remain unchanged and linked to the original batch. | test_batch_correction | — |
| W16 | 12, 14, 15 | State transition | Preselect the preferred version and its default dose for the latest eligible product. Keep two versions selectable. Copy named doses only on confirmation. Edit the copy. Original stays unchanged. Switch back and check displayed dose. | test_version_doses | — |
| W17 | 7, 16, 18, 31, 36 | Mobile journey | Log water directly from a row without a form. Use water and feed from both the row and bottom selection bar. On first feed enter the dose. Test saving a preset and declining it separately. Confirm 3 ml/L once for five pots without entering volumes. Each event shows 3 ml/L on the intended version. Missing dose blocks submission. | test_confirm_concentration | — |
| W18 | 33, 37 | State transition | Backdate an archived product without reactivation. Archive the preferred version. Remove it from daily choices and defaults. Reject a stale selection without saving. Then backdate its use explicitly, verify it stays archived, then reactivate. Other versions remain unchanged. | test_archived_formulation | — |
| W19 | 34 | Regression | Correct a label typo without creating another version. Preserve recorded dose and snapshot. | test_correct_formulation | — |
| W20 | 15, 35 | Decision table | Set a second preset as default and verify it replaces the first. Clear it and verify zero defaults. Switch versions with and without a default. A one-off override never becomes the default. Save a preset only by opt-in. | test_default_dose | — |
| W21 | 24, 39 | Sequence | Start each choice with ten batch events and one correction. Preview 10 affected and 1 modified. In a separate run modify a second event before confirmation. Require a fresh decision showing 10 affected and 2 modified before applying undo. In the original runs, undo all leaves zero effective batch entries. Keep modified leaves only the corrected entry. Cancel leaves all ten effective. Preserve unrelated later actions. | test_modified_batch_undo | — |
| W22 | 40, 41, 42 | Boundary | Use a controlled clock. Delete a backdated event with a revision and snapshot. Immediately exclude it from history, dates and suggestions. Restore just before day 30. On separate fixtures reject at and after expiry. Run automatic cleanup twice. After each run query the working database directly. Verify expired event details, revisions and snapshots are absent. Compare other batch members and unrelated records with their original values. | test_recovery_window | — |
| W23 | 25, 38, 40, 41 | Ordering | Interleave feed and supplement events. Verify each action suggests its own latest eligible product by occurrence time. Add an older event later. Preserve the latest eligible selection. Delete and restore the latest event to verify recalculation. | test_latest_by_occurrence | — |
| W24 | 43 | Access | Verify owner sign-in and authenticated access over HTTP. For each of anonymous, expired and unrelated sessions deny reads, writes, exports and restores server-side. Exercise exports and restores when available. Verify no data returned or changed and no public signup. | [T02 HTTP cases](#t02-owner-review), [T03 cases](#t03-test-design) | ✓ 2026-12-16 catalogue, pots |
| W25 | 1, 2, 4 | Equivalence | Create two pots with only the same name. Check distinct IDs, empty timelines and unknown water, feed and supplement dates. Record care for one pot and verify the other stays unchanged. | [T03 cases](#t03-test-design); [T06 cases](#t06-test-design) | ✓ 2026-12-17 naming and care |
| W26 | 25, 32 | Boundary | Use two UTC instants on the same UTC date across local midnight. Verify separate local dates and UTC persistence. Correct the occurrence time and inspect the note. Backdate the first known event and verify the timeline starts there. | test_local_timeline | — |
| W27 | 30 | Configuration matrix | Under the [v0.1 scanning decision](../PRD.md#deferred-label-scanning), in private and demo installations assert that draft requests cannot reach the label reader. Keep an isolated positive test using a fake client. | [T02 reader case](#t02-owner-review) | ✓ 2026-12-16 private, demo pending |
| W28 | 30, 43 | State transition | On mobile, show an empty collection only after a successful empty response. Show sign-in for an expired session and a retry action on load failure. Verify the demo marker remains visible with empty and populated demo data and is absent in private mode. | [T02 mobile case](#t02-owner-review) | ✓ 2026-12-16 private, demo pending |
| W29 | 9, 11, 12 | Isolation | For one product create two versions with soil directions named Maintenance and Growth at positions 0 and 1 on each. Reverse the order on one version and reload both. Verify independent order and the negative cases in PRD-27 and PRD-30. | test_direction_uniqueness_is_scoped_to_formulation | — |
| W30 | 19, 20, 21, 24, 25, 32, 39, 40, 41 | State transition | Check all three list dates and the timeline after every step of the sequence below. | test_effective_dates_follow_corrections_undo_delete_and_restore | — |
| W31 | 44 | Boundary | Create pots from a pasted list or one after another. Trim names, skip blank lines, allow 1 to 30 characters and 1 to 200 names. Show repeated names before confirming. Any invalid name creates nothing and is reported by line. | [T03 cases](#t03-test-design) | ✓ 2026-12-16 API, mobile |
| W32 | 1, 28, 44 | State transition | Replay pot creation after a lost response with the same request ID and names. Return the original pots without creating more. Reject the same ID with different names. | [T03 cases](#t03-test-design) | ✓ 2026-12-16 API, mobile |

W01, W02 and W11 exercise [Product rules](products.md#product-fields). Use the [label reading plan](label_reading.md) for draft warnings even when manual entry accepts omissions.

W30 uses local days in one month. Assert the tuple (last watered, last feed, last supplement) by occurrence time on the list and after reload. Keep an unrelated pot unchanged.

| Action | Expected tuple |
|---|---|
| Start with no effective history | (unknown, unknown, unknown) |
| Feed with water on day 2 | (2, 2, unknown) |
| Apply silica with water on day 5 | (5, 2, 5) |
| Batch feed with water on day 8 | (8, 8, 5) |
| Correct that pot's batch entry to day 3 | (5, 3, 5) |
| Undo all entries in that batch | (5, 2, 5) |
| Delete the silica event | (2, 2, unknown) |
| Delete the original feed | (unknown, unknown, unknown) |
| Restore silica within the recovery window | (5, unknown, 5) |
| Restore the original feed last | (5, 2, 5) |

Repeat W08 and W21 with the W30 date assertions. For each pot use only surviving events. Check the edited member separately when keeping modified entries.

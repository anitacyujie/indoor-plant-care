# Workspace v0.1 QA plan

Draft for owner review. [Requirements](../PRD.md#v01-workflow) and [existing product rules](products.md). All tests below are proposed. Mutation results pending.

When implementing W01, replace invalid API fixtures that rely on absent NPK or empty directions with malformed supplied data, such as partial NPK. Keep rollback coverage.

## Risks

- High (R1, R4, R5). Missing or misassigned history after retries, corrections or migration. Compare complete fixtures and unrelated records.
- High (R3, R6). Live label calls or access to private data in the wrong installation. Use isolated fake clients and test anonymous access.
- Medium. Lost input and unstable rows interrupt mobile care. Exercise both entry points and recovery.

## Gaps

W01–W27 are unimplemented acceptance cases. Implement each with its owning v0.1 ticket after case review. Replace each proposed name with a file and test identifier when the test lands. Record a dated mutation result before closing that rule. All mutation results below are pending.

| ID | Technique | Cases and expected result | Proposed test |
|---|---|---|---|
| W01 | Equivalence partitions | On mobile verify no NPK inputs or missing-NPK prompt. Personal dose is optional. For each role supply brand, name, role and form. Omit NPK and omit directions or send []. Both create and read back. Missing or blank required fields fail. Malformed supplied directions still fail. | test_minimal_product |
| W02 | Regression | Update an unrelated field without losing prior directions. For full replacement send the existing directions. Verify a basic edit preserves existing NPK. Check a second product stays intact. | test_preserve_directions |
| W03 | State transition | Archive latest eligible product. Exclude it from defaults and picker. Reject stale daily selection. Keep prior snapshots. | test_archive_product |
| W04 | Decision table | Require product for feed and supplement, allow plain water. Only import accepts missing historical product. | test_product_requirement |
| W05 | Boundary and snapshot | Label 5, default 3, actual 2 ml/L. Next default remains 3. Later edits preserve 2. Reject missing actual dose for new product use, including backdated entries. Accept plain water without dose. | test_dose_snapshot |
| W06 | Decision table | Water, wet feed, dry feed and silica each change only their specified dates. Backdating preserves newer dates. | test_event_effects |
| W07 | State transition | Same request retried once yields one event per pot. Changed payload with reused ID fails. Stale second pot rolls back the first. | test_batch_atomicity |
| W08 | Sequence | Two same-name pots. Undo first batch after a later action. Later action survives. | test_targeted_undo |
| W09 | Mobile journey | Search, select matches, remove one, cancel, retry, open detail, return. Trigger a stale write. Show an unsaved error and retain dose, note, occurrence time and selection. Resolve the conflict and retry successfully once. Selection, visible row and scroll remain stable. | test_mobile_list |
| W10 | Isolation | Anonymous and unrelated identities cannot read or write private records. Reset synthetic demo and verify independent fixture unchanged. | test_workspace_isolation |
| W11 | Migration | Upgrade populated SQLite fixture. For two products with distinct NPK, compare IDs, all three percentages, basis and direction order on each initial formulation. Repeat after restore. Archive and personal dose start empty. Accept missing NPK after upgrade. Reject partial NPK. Verify existing directions survive. Recover into a fresh file and compare. | test_upgrade_and_restore |
| W12 | Decision table | Liquid and powdered supplements both leave last feed unchanged. A liquid fertilizer updates feed. | test_role_effects |
| W13 | Sequence | Same formula twice keeps one version. Different formula creates a second version under the same product. Old history survives. | test_formulation_history |
| W14 | Equivalence | Create two named doses without a label direction. Choose one and override for a single use. Neither preset changes. | test_named_doses |
| W15 | Sequence | Apply one product and dose to ten pots. Remove one mistaken event. Nine remain unchanged and linked to the original batch. | test_batch_correction |
| W16 | State transition | Keep two versions selectable. Copy named doses only on confirmation. Edit the copy. Original stays unchanged. Switch back and check displayed dose. | test_version_doses |
| W17 | Mobile journey | Use water and feed from both the row and bottom selection bar. On first feed enter the dose. Test saving a preset and declining it separately. Confirm 3 ml/L once for five pots without entering volumes. Each event shows 3 ml/L on the intended version. Missing dose blocks submission. | test_confirm_concentration |
| W18 | State transition | Archive one version, backdate its use explicitly, verify it stays archived, then reactivate. Other versions remain unchanged. | test_archived_formulation |
| W19 | Regression | Correct a label typo without creating another version. Preserve recorded dose and snapshot. | test_correct_formulation |
| W20 | Decision table | Switch versions with and without a default. A one-off override never becomes the default. Save a preset only by opt-in. | test_default_dose |
| W21 | Sequence | Edit one of ten events. Test undo all, keep the edited event and cancel independently. Preserve unrelated later actions. | test_modified_batch_undo |
| W22 | Boundary | Delete a backdated event. Exclude it immediately. Restore just before day 30. On separate fixtures reject at and after expiry. Repeat cleanup and check other records survive. | test_recovery_window |
| W23 | Ordering | Add an older event later. Preserve the latest eligible selection. Delete and restore the latest event to verify recalculation. | test_latest_by_occurrence |
| W24 | Access | Owner can sign in. Reject anonymous reads, writes and restores. No public registration. | test_owner_access |
| W25 | Equivalence | Create two pots with only the same name. Check distinct IDs and empty timelines. | test_name_only_pots |
| W26 | Boundary | Use two UTC instants on the same UTC date across local midnight. Verify separate local dates and UTC persistence. Backdate the first known event and verify the timeline starts there. | test_local_timeline |
| W27 | Configuration matrix | In private and demo installations assert that draft requests cannot reach the label reader. Keep an isolated positive test using a fake client. | test_reader_isolation |

Once implemented, W01 replaces the required fields in PRD-01, mandatory fertilizer NPK in PRD-10 and the empty-list rejection in PRD-20. Verify both the schema and SQLite constraints. Preserve validation of supplied NPK values and basis. Keep the current suite green until the first red test. Review label draft completeness separately from manual entry. For each rule record a targeted mutation, observed failure and restoration in the feature plan. Run the full checklist before committing.

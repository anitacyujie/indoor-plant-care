# Indoor Plant Care | Product requirements

Status: approved direction, planned functionality. The private catalogue covers owner sign-in, product labels, growing media and taxa. The label draft endpoint runs only in isolated tests. See [terms](../GLOSSARY.md), [architecture](architecture.md) and [v0.1 QA](qa/workspace.md).

## Outcome

A grower can walk through a collection on a phone, record care in place and undo a mistake without losing the next row. The same application should demonstrate reliable writes with synthetic data. No private deployment identifiers belong in examples.

[Spec #2](https://github.com/anitacyujie/indoor-plant-care/issues/2) defines v0.1 acceptance criteria and links the implementation tickets. See the [roadmap](roadmap.md) for later releases.

## v0.1 workflow

1. Create a pot with only a name. Open all active pots in stable order. Names may repeat. Show unknown dates explicitly. Distinguish a successfully loaded empty collection, a sign-in prompt and a failed load with retry. Identify the demo installation even when the collection is empty. Support search, select all matching pots, remove individual selections and cancel without losing the selection.
2. Register a fertilizer or supplement before use. Require brand, name, role and physical form for new products. Legacy imports may temporarily lack form. The quick registration form offers an optional personal dose and omits NPK inputs. Label directions are optional. Preserve existing NPK values when editing basic details. Keep optional NPK on the formulation for later review and editing. Keep existing validation for supplied values. Offer the latest eligible product for the action. Archived products leave the picker and keep their history.
3. Prefill the personal dose when available. Keep the label recommendation, personal default and actual dose independent, including units and reference volume. Support named personal doses independent of label directions. Require an actual dose for every new product use, including backdated entries. Plain water needs no dose. Require a registered product for every new feed or supplement, including backdated care.
4. Plain water changes the watering date. A feed with water updates watering and fertilizer together. Fertilizer alone changes only fertilizer. Silica in water updates watering and supplement together. One action produces one entry per pot.
5. Keep the visible row stable after saving. Retain the search and scroll position across detail views. Support backdating and undo. Show “Not saved” only after confirmed rejection or rollback. For an ambiguous timeout or lost response show “Pending confirmation”. Retry the identical payload with the original request ID and show “Saved” after confirmation. Keep the selected pots, dose, note and time for retry. Retrying the same submission must never duplicate an entry.
6. Start with the formulation on hand. Create a version when a different formulation is acquired. Rebuying the same formula changes nothing. Keep active and archived products only. Exclude purchasing, pricing and inventory management.
7. Apply one product and one actual dose across a product batch. Use separate batches for different doses. Correct an individual pot while retaining the original batch link and other pots' events.
8. Allow concurrent formulation versions. Preselect the preferred version and let the grower switch. Named doses belong to a version. Copy presets only on confirmation, keeping the copies independent.
9. Display the selected version and dose before saving. One confirmation accepts the displayed dose as actual. For diluted products keep the concentration, such as 3 ml/L. No per-pot volume, prepared volume or jug count is required.

## v0.1 decisions after review

- Archive or reactivate a formulation independently of its product. Correct a transcription error in place. A real change in composition gets a new version. Preserve recorded doses and snapshots.
- Select the most recently used eligible product by occurrence time among effective events for the action. Backdating does not make an older use the latest. Backdating may explicitly select archived products or versions without reactivating them.
- Each version can have one grower-selected default among its named doses. One-off overrides never replace the default. With no default, choose a preset or enter the actual dose. Saving it as a preset requires opt-in.
- Offer water and feed shortcuts on every row and in the bottom selection bar. On first use enter a dose and optionally save it as a preset. Allow a note and correction of occurrence time. On batch undo with modified entries, display counts and offer undo all, keep modified entries, or cancel. Preserve unrelated later actions.
- Deleting a care event immediately hides it from regular history and removes its effects on dates and defaults. Restore it before 30 days have elapsed from deletion. At expiry deny restoration immediately, even if cleanup is delayed. Automatically purge expired details, revisions and snapshots from the working database. Restoring recomputes the affected history. This policy concerns deleted care events only.
- Provide single-owner sign-in and private access checks. Disable public registration. Use synthetic data for demo testing. Public deployment remains outside v0.1.

- Start each pot's timeline at its first known event. Store instants in UTC. Display times and group days using the workspace's local calendar.

- Historical import policy for later releases allows unknown products on legacy events only. No import workflow ships in v0.1.

## Deferred: label scanning

Registration is infrequent and a scan saves only a few minutes. Use manual entry for v0.1. Retain the existing reader, fixtures and regression tests. [T01](https://github.com/anitacyujie/indoor-plant-care/issues/3) isolates draft checks without changing behavior. [T05](https://github.com/anitacyujie/indoor-plant-care/issues/7) simplifies registration. The separate v0.1 release decision disables scanning in both private and demo installations. Spec #2 independently requires the demo to disable paid calls. Defer scanning UX, model calls and further evaluation.

If revisited, use photos to prefill product details. Let the grower review and edit extracted NPK. When NPK is entirely absent, skip the prompt and allow registration if other required fields are valid. Only persist complete, validated NPK and basis. Preserve unknown values as unknown. Defer nutrient comparisons.

## Release gates

Use synthetic fixtures for public demos. Verify anonymous and unrelated sessions cannot read private files, exports or records. Restore an isolated backup and compare identifiers, amounts, timestamps and file checksums. Keep the prior system available until discrepancies are resolved.

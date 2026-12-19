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

## T06 single-pot watering

Tap the water drop on a pot row to record plain water immediately. Tap elsewhere on the row to open its history. Show relative dates for water, feed and supplement (Today, Yesterday, 3 days ago or Unknown). Keep rows and scroll position stable. Only the submitting pot locks while saving. Other pots can save independently.

Use the tap time for occurrence and the first successful server write for entry. Store both in UTC. Use a configurable workspace calendar, defaulting to `America/Los_Angeles`, even when the device travels. Keep every same-day watering.

While the page stays open, tap the same water button after an uncertain outcome to retry the original request unchanged. Never retry automatically. A confirmed rejection permits a fresh submission. On a stale version refresh that row and explain the conflict before the grower decides whether to tap again. Reload discards pending requests and reads current server history. A new tap after reload can create another event.

On each confirmed save, replace that row's water button with Saved and Undo for five seconds from confirmation. Undo immediately without a prompt. Restore the water button on expiry. Reload ends the shortcut. In history, offer Undo under the event menu for effective standalone plain-water entries of any age. Require confirmation there. Both paths reverse only that operation, preserve later care and recompute dates. Undo keeps the audit trail and has no recovery window. Batch undo belongs to T17 and T18.

Report a rejected undo as failed. For an uncertain undo, ask the grower to refresh and check history. Keep no pending undo request. If the event still appears, the grower can undo it there.

Show exact local dates and times newest first, grouped by occurrence day. Initially include today and the previous 29 local dates. Collapse older entries behind Show earlier history with a remaining count. Each expansion starts at the newest remaining day and includes the preceding 29 dates, skipping empty gaps. Allow collapse back to the initial view.

## T07 batch watering

Water several pots from the bottom bar in one submission. Delivered as [T07a–T07i](https://github.com/anitacyujie/indoor-plant-care/issues/9), one vertical slice each.

Select enters selection mode. There a tap selects or deselects a pot instead of opening its history. Select all matches selects only the pots visible in the current search. Changing the search keeps earlier selections. The bottom bar shows Water with the selected count, including selected pots hidden by the search.

Water opens a review sheet that lists every selected pot. Pots sharing a name appear separately. Pots hidden by the search are marked, with their count, so nothing is watered unseen. The grower can remove a pot, cancel and keep the selection, clear the selection or confirm once.

Confirming records one care operation with one plain-water event per pot. All events share the confirm time as occurrence time. A batch holds 1 to 200 distinct pots. Save all or nothing: a stale or unknown pot writes nothing for any pot. The conflict names every stale pot with its current summary. The sheet shows Not saved, marks those pots, refreshes their dates and keeps the selection. A confirmed save clears the selection.

Retry as in T06. On an uncertain outcome show Pending confirmation and resend the identical request only when the grower confirms again. Recognize a replay before checking versions. Compare the pots as a set, ignoring order. Refuse the same request ID with different pots, versions or time. Lock the selected pots' water buttons while pending. After Not saved, a new confirm sends a new ID with current versions.

T07 offers no batch undo, neither after saving nor in history. History marks batch members and offers them no single-pot Undo. The single-pot endpoints refuse batch operations. Batch undo and corrections belong to T17 and T18.

## Deferred: label scanning

Registration is infrequent and a scan saves only a few minutes. Use manual entry for v0.1. Retain the existing reader, fixtures and regression tests. [T01](https://github.com/anitacyujie/indoor-plant-care/issues/3) isolates draft checks without changing behavior. [T05](https://github.com/anitacyujie/indoor-plant-care/issues/7) simplifies registration. The separate v0.1 release decision disables scanning in both private and demo installations. Spec #2 independently requires the demo to disable paid calls. Defer scanning UX, model calls and further evaluation.

If revisited, use photos to prefill product details. Let the grower review and edit extracted NPK. When NPK is entirely absent, skip the prompt and allow registration if other required fields are valid. Only persist complete, validated NPK and basis. Preserve unknown values as unknown. Defer nutrient comparisons.

## Release gates

Use synthetic fixtures for public demos. Verify anonymous and unrelated sessions cannot read private files, exports or records. Restore an isolated backup and compare identifiers, amounts, timestamps and file checksums. Keep the prior system available until discrepancies are resolved.

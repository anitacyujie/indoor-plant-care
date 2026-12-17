# Workspace architecture proposal

Keep FastAPI, SQLAlchemy, Alembic and SQLite for the first release. Reassess storage if measured contention or hosting requires it. Keep the existing products, growing_media and taxa modules. Follow the [scanning decision](PRD.md#deferred-label-scanning). Verify reader isolation with the [release tests](qa/workspace.md).

## Interfaces and ownership

| Module | Interface | Responsibility |
|---|---|---|
| Products | register, eligible, archive | Validate supplied directions, separate personal defaults and provide immutable event values |
| Pots | create, list, timeline | Stable IDs, scope checks, deterministic order and paged history |
| Care | record, undo, summarize | One transaction per submission, event effects, corrections and date calculations |

Routes validate input and obtain identity on the server. The application resolves the workspace before any lookup. Existing ID-only queries and global uniqueness rules need review before deployment. Never accept a browser-supplied owner as proof of access.

## Private catalogue access

The [owner session](learn.md#owner-session) protects the existing catalogue in one private database. Product and growing medium IDs survive sign-out. The server verifies a signed application assertion on each request, including the configured issuer, audience, expiry and exact email address. A valid assertion alone cannot read or change the catalogue. Writes also require the configured origin.

The `owner_sessions` table stores a digest of each random session token, the authenticated subject, a fixed expiry and the revocation time. The raw token stays in a secure cookie. Recording revocation locally lets the server reject replay while Access logout propagates. Run the [database migration](../README.md#quick-start) before sign-in.

Local examples use a synthetic key and an empty database. Live setup requires a Google-only Access policy for the owner's account covering every path, an HTTPS origin accessible only through Access, and [private configuration](reference.md#app_origin). Live sign-in and deployment remain unverified.

## Single-pot water in T06

The private database represents one workspace. The [water endpoint](reference.md#post-potspot_idwater) claims a UUID in `care_operations` before conditionally incrementing `pots.version`. The request ID doubles as the operation ID. A retry compares the stored pot, expected version and occurrence instant in `care_events`. Each operation and pot pair is unique. A failed transaction releases the key. Only plain water is supported.

[History](reference.md#get-potspot_idhistory) reads effective events once per detail view. The phone groups them in local date windows, trading a larger initial response for in-place expansion. [Undo](reference.md#post-potspot_idundooperation_id) timestamps the operation once and advances the pot version in the same transaction. Summaries take the maximum effective occurrence. No deletion or recovery record is created. No open T06 decisions remain.

## Proposed write path

1. Send a request ID, action, occurrence time, distinct pot IDs and expected versions, plus product and actual amount when applicable.
2. Within the workspace, check the request ID and payload fingerprint before freshness checks. Return the prior outcome for a matching retry and reject conflicting reuse.
3. Validate the product and all targets. Store one operation, one event per pot and product snapshots. Check every conditional update count. Roll back the entire transaction on stale versions or failure.
4. Derive row summaries from effective events ordered by occurrence time. Preserve entry time separately. Undo targets the operation and preserves unrelated later writes. Preserve the form until the outcome is known. On an ambiguous failure replay the unchanged request. After a confirmed conflict refresh stale versions and submit the revised payload under a new ID. Follow the [timeline and calendar rules](PRD.md#v01-decisions-after-review).

## Data and migration

Use stable pot IDs and workspace-scoped request uniqueness. Preserve each product ID. Create one initial formulation per legacy product. Attach its existing NPK values, basis and ordered label directions to that version. New personal dose and archive fields start empty. Snapshot the actual amount, units and product identity. Reject deletion that would erase referenced history. Legacy event import is outside v0.1.

Use separate credentials, sessions, databases, file stores and backups for demo and private installations. Fail closed on missing configuration. Use synthetic fixtures for both sides of isolation tests. Verify restore before cutover. See [QA](qa/workspace.md).

## Product and batch decisions

Keep brand and name on the product. A formulation version belongs to one product. Retain a version reference and a historical snapshot on each use. Scope named personal doses to a formulation version, independent of label directions. Snapshot the selected version on use. Switch versions without carrying a stale dose across. Use role for care dates. Legacy additive records do not establish physical form. Never infer missing doses from current defaults.

Store one shared choice per submission and independent per-pot events. A correction targets one event and preserves its batch provenance. Recompute only the affected history. No purchase or stock ledger.

## Corrections, access and retention

Authenticate a single owner on the private installation. Check access on reads and writes, including restore and export. Keep public registration out of v0.1. For a backdated entry, allow explicit selection of an archived product or formulation without changing its status.

For migration, map each existing product and its directions to an initial formulation. Preserve identifiers and order. Test label draft completeness separately from manual entry.

Batch undo must check for edits again at confirmation. Present the current affected count and modified count. Never restore an old list snapshot. Recompute the latest eligible product by occurrence time and the dose by the selected version's default.

For explicit care-event deletion use a server deletion timestamp. Deny restore at or after expiry even when cleanup runs late. Plan retry-safe cleanup of expired event details, including dependent revisions and copied snapshots. Preserve unrelated batch members. Avoid retaining deleted content in retry responses. See [ADR 0005](adr/0005-care-event-retention.md). Database cleanup cannot erase pre-existing external backups. Backup retention and reconciliation on recovery require a separate operational policy before production use.

## Decision records

- [Record care per pot](adr/0001-pot-as-care-unit.md)
- [Preserve product details at the time of use](adr/0002-product-snapshots.md)
- [Isolate the demo from personal records](adr/0003-separate-deployments.md)
- [Version formulations within a product](adr/0004-formulation-versions.md)
- [Limit recovery of deleted care events to 30 days](adr/0005-care-event-retention.md)

# Ideas Backlog

Ideas that came up during development but are out of scope for now. Each entry notes why it was deferred and what it depends on.

## Label scanning

Keep the existing reader and tests. [Manual registration](PRD.md#deferred-label-scanning) takes priority over further evaluation or a scanning UI.

## Data model

### Shared medium component reference data
A `medium_components` reference list describing each component's properties: drainage, aeration, moisture retention, stability, nutrients.
- **Why:** the UI could explain why a growing medium is put together the way it is.
- **Depends on:** GrowingMedium.

### Plant supports (e.g. moss poles)
A moss pole is a support, not the growing medium in the pot: a Monstera on a moss pole still grows in its aroid mix. See the [roadmap](roadmap.md) for per-pot moss pole tracking.
- **Idea:** a supports field on pots (moss pole, coir pole, trellis), possibly with a reminder to re-wet or top up the moss.
- **When:** if users want reminders for it.

### Weight or volume basis for liquid concentrations
Liquid labels may state nutrient percentages by weight (w/w) or by weight per volume (w/v). Australia's labelling code requires w/v for liquids; the EU allows either mass or volume. Add a `concentration_basis` (`w/w` / `w/v`) to `Npk`.
- **Why:** turning a dose in ml into grams of a nutrient needs w/v, or w/w plus the liquid's density. It does not affect NPK range checks.
- **When:** when dose math is added (e.g., nutrients delivered per watering).

### Secondary nutrients and micronutrients
Labels list calcium, magnesium, sulfur, and micronutrients (Fe, Mn, Zn, Cu, B, Mo) in the guaranteed analysis. Since prompt `label-v6`, the label reader starts `notes` with one fixed-format sentence for them, including the forms under each nutrient and under nitrogen: `Analysis: N (3.4% Ammoniacal Nitrogen, 5.6% Nitrate Nitrogen); Ca 6.0%; Mg 1.5% (1.5% Water Soluble Magnesium).`
- **Why:** growers ask whether a fertilizer already has Ca and Mg (so no separate CalMag is needed), or whether it contains urea; structured values could answer that and compare products (e.g. an agent recommending a fertilizer).
- **Idea:** a list of nutrients on Product (symbol, percentage, forms), validated like NPK. A one-off script parses the `Analysis:` sentence into it, so nobody reads the photos again.
- **Confirmation effort:** more fields should not mean more for the user to check. Dose and frequency can burn roots, so the draft asks the user to check them; nutrients only inform choices, so they sit in a collapsed section, prefilled, and saving does not require opening it. Fields in `uncertain_fields` are pointed out either way.
- **When:** when product comparison or feeding advice needs them.

### Keep the upper end of a range
A range on the label ("2 to 3 tsp") is saved as its lower end, flagged in the draft. The upper end is lost once saved.
- **Idea:** an optional `amount_max` (and a shortest interval) on label directions, so a care plan can show the allowed range.
- **When:** if users want to see how far they may raise a dose.

### Case-insensitive names beyond ASCII
SQLite's `lower()` folds only ASCII letters, so the product identity index and the unknown-form check treat "Émeraude" and "émeraude" as different products, while Pydantic compares `use` names with `casefold`. This predates formulations; found in the T04 review.
- **Idea:** store a normalized key column (Python `casefold`) and index that instead of `lower(...)`.
- **When:** when a non-ASCII brand or name is entered twice in different case, or before PostgreSQL.

## Input checks

### NPK soft warnings
The schema only rejects impossible NPK values (each 0-100). Values that are possible but unusual should ask the user to confirm instead of being rejected. Write this as a pure function (e.g. `npk_warnings(npk) -> list[str]`), not as a schema rule, since a schema can only accept or reject. Compare in oxide basis, converting elemental values first (EU factors: P = P2O5 × 0.436, K = K2O × 0.830).
- **Thresholds, each just above the strongest known single material** (sources were read in full):
  - N > 46: urea is 45-46 (UMD Table B-5, UMass, NMSU A-133). Only anhydrous and aqua ammonia are higher, and they are not used indoors.
  - P2O5 > 61: water-soluble monoammonium phosphate is 12-61-0 (Haifa MAP).
  - K2O > 63: potassium chloride is 60-63 (UMD Table B-5).
  - N + P2O5 + K2O > 100: the highest total found was potassium metaphosphate, 0-59-39 (UMass).
  - All three are 0 for a fertilizer: probably not filled in.
- **Limit:** these catch typos like 90 for 9, not "too strong for houseplants"; that needs label data for houseplant products, and no reliable source was found.
- **When:** after the core API works; the API then returns warnings and saves only after the user confirms.

### Duplicate growing medium warning
Two media with different names but the same method and the same components and parts (in any order) are allowed, since they may be adjusted apart later. But it is often a user forgetting an existing one.
- **Idea:** when saving, find a medium with the same method and component set, and ask "this matches 'Aroid mix'; use that one instead?". Saving still works after confirming.
- **Why not reject:** some matches are on purpose, "the same" is a cross-row comparison no constraint can express, and the same components can mean different care (LECA in soil vs. semi-hydro), so method must match too.
- **When:** with the NPK soft warnings, after the core works; the API then returns warnings and saves after the user confirms.

## User features

Group concepts below are exploratory. The unit of care is a pot.

### Environment conditions per group (e.g., humidity)
Plants in the same family can need different humidity (Philodendron and Anthurium more than Monstera and pothos), which is one reason groups are defined by care rather than taxonomy. Plans and logs cover care actions (fertilize, repot, water), not conditions.
- **Idea:** a target humidity range on each group, shown alongside its plans.
- **When:** after the core works.

### Copy a group
Create "Variegated aroids" from "Aroids" with the same taxa, growing medium, and plans, then lower the fertilizer dose.
- **Depends on:** CarePlans.

### Explain hydroponic label terms for semi-hydro groups
Hydroponic directions often split by system: "recirculating" (a pump moves the solution) and "non-recirculating" (it stands still). Few houseplant growers know these terms. A LECA or pon pot with a reservoir is still water, so it matches non-recirculating; pumped systems are rare indoors.
- **Idea:** when a care plan is made for a `semi_hydro` group, suggest the non-recirculating direction first and explain both terms in a short hint.
- **Why not in the label data:** `use` keeps the label's own words, so the draft stays checkable against the photo; the explanation belongs in the UI.
- **Depends on:** CarePlans, and the open decision on which directions fit semi-hydro.

### Plant diary (optional, per pot)
A diary for individual plants: growth over time, photos, and notes. Off by default; the user turns it on for the pots they want to follow.
- **Why optional:** the core flow never asks users to register every plant. The diary is a deeper layer for the plants someone wants to watch closely, so growers who think in groups are not affected.
- **Why in this app:** users should experience one app, not two linked ones. A separate app would need either jumping between apps or one frontend over two backends, which adds shared auth and a third thing to deploy.
- **Shape:** an `app/diary/` feature; diary entries refer to a pot and are deleted with it.
- **Main new work:** photo storage. Photos go neither in the database nor in git: local files in development, object storage (e.g. S3) once deployed.
- **Possible AI angle:** diagnosing problems from a plant photo (deficiency, pests, sunburn) as another system to evaluate.
- **Also the base for:** plant experiments (below), which need individual plants to compare.
- **Depends on:** pots.

### Plant experiments (citizen science)
Users run controlled experiments with their own plants, e.g. two plants of the same cultivar, same spot, different fertilizer, and record the results over time.
- **Experiment design guidance:** same cultivar and size, same location, change one variable only.
- **Measurable outcomes:** new leaf count, fenestration count, leaf length, plus periodic photos. Avoid subjective ratings alone.
- **Aggregation:** results are only meaningful across many users running the same experiment.
- **Feeding back into care data:** never overwrite sourced data. Add aggregated results as a separate source type (`community_experiment`) shown alongside other sources.
- **Privacy:** photos and location need explicit consent.
- **Depends on:** optional individual plant profiles, which are out of the MVP; groups are too coarse to compare two plants.
- **Scope:** A first version could be single-user only (no aggregation).

## Testing

<a name="automated-mutation-testing-with-mutmut-roadmap-step-3"></a>

### Automated mutation testing with mutmut
So far every test was verified by hand: break the code with a targeted change, confirm the test fails, restore. These scripts are not kept in the repo. Automate it once Docker exists.
- **Tool: mutmut.** Most widely used Python mutation tester, actively maintained. It needs `fork()`, so it does not run natively on Windows ("you must run inside WSL"); run it inside the backend Docker container instead.
- **Keep it separate from the normal test run.** It reruns the suite once per mutant, so it is far slower. Run it on demand (later: nightly in CI), not on every `pytest`.
- **Keep doing targeted manual mutations too.** Tools make mechanical changes (`<` to `<=`); cases like a test passing because a different rule rejects the data ("two locks") need knowledge of the business rules.
- **Alternatives considered:** cosmic-ray (mature, works on Windows, more setup steps); pytest-gremlins (simplest, a pytest plugin, but alpha and first released Jan 2026); mutatest (unmaintained since 2022).

## AI drafting from web sources (AI feature 2)

Notes for drafting a care plan and growing medium for a new genus group from multiple sources.

### Source rules
- Read every source in full before citing it; never cite a claim seen only in a search summary.
- Record disagreements between sources as disputed points instead of picking one silently.

### Source type
Give each source a `kind` (e.g. `peer_reviewed`, `extension`, `grower`, `commercial`, `community_experiment`).
- **Why:** source reliability varies widely. The UI could show "backed by research", and disputed points could show which side has stronger sources.

### Sourcing from published research
Prefer open-access papers via scholarly APIs (OpenAlex, Semantic Scholar, PubMed Central OA subset) over scraping publisher sites, which usually prohibit it. Papers suit measured values (e.g. nutrient rates, substrate properties); most study commercial production, so home-care advice still comes mainly from extension services.

### Copyright and scraping
Store facts (numbers, ratios, component names) and write our own descriptions; never copy source text. Respect each site's terms and `robots.txt`, and rate-limit requests.

## API

### Prevent lost updates (optimistic locking)
PUT replaces a whole resource. If a product is edited in two tabs, the second save silently overwrites the first. Add a version (or `updated_at`) that PUT must send back; on mismatch return 409 and ask the user to reload. Same idea as JPA `@Version`.
- **When:** with multiple users, or if the frontend makes concurrent edits likely.

### One recording path for water, feed and supplements
`care.record` (T07a) waters a set of pots under one request ID: replay before the version check, then all or nothing. Feed and supplements (T11, T12, T16) need the same guarantees. Only what was applied differs: product snapshot and dose ([ADR 0002](adr/0002-product-snapshots.md)), which dates change and which fields are required.
- **Idea:** add an immutable `action`, shared by every pot in the operation (one submission cannot mix doses, W15). Plain water is one action. A replay must compare the action too, or the same key could turn a watering into a feed. Test that case and mutate it.
- **When:** as a T11 prefactor, once the snapshot fields are settled. Keep the T06 and T07 tests unchanged.
- **Not repotting (roadmap 0.4):** repot, merge and split change the pot itself (medium, interval history, provenance), and merge and split create or retire pots. Reuse only request ID replay and the version check, extracted as small helpers once a second caller exists.

### Precise error location for cross-field rules
Rules that look at a whole list (e.g., "several label directions each need a `use`") report their error at `body`, not at the field. A form cannot highlight the right row.
- **Idea:** raise the error with a location such as `label_directions[0].use`.
- **When:** when the frontend shows validation errors per field.

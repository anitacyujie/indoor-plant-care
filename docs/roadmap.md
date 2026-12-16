# Delivery plan

See the [v0.1 requirements](PRD.md) for scope and deferred label scanning. Later milestones are provisional.


| Version | Observable outcome |
|---|---|
| 0.1 | Sign in to a private catalogue, register products, add pots by name, search and select rows, record water, feed or supplements, inspect history and undo a batch |
| 0.2 | Estimate watering intervals, track moss poles independently and defer flush reminders |
| 0.3 | Manage supplies, version mixes and compare private photos and observations over time |
| 0.4 | Repot, merge and split pots without losing provenance |
| 0.5 | Track propagation batches from multiple sources through rooting and placement |
| 1.0 | Rehearse backup, import, reconciliation and recovery before switching systems |

Each release needs a runnable example, a reviewed QA plan and repeatable tests. Exercise access controls and recovery from the first release. Group management, research workflows and model calls are outside this release plan.

## Later rules to preserve in the design

- Use the last watering per local day for statistics. Keep all effective events, including multiple waterings on one day. After four distinct days, take the median of the last three to five gaps including long gaps. Flag an uncalibrated pot for inspection after ten days since its last watering.
- A pole-only refill leaves soil timing alone. A flush counts as watering. After more than 30 days from first watering, latest flush or medium replacement, offer a seven-day snooze.
- Reset interval history on repot, merge or physical split. Merge includes one settling watering. Reversing an erroneous merge preserves later records for reassignment.
- Rooting rate uses starting quantity less accidental losses as denominator. Show pending material separately. Count rooted cuttings, placed cuttings and new pots independently.

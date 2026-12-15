# Documentation checks

Run the checker from backend with `python tools/check_docs.py`. Run the negative cases with `python tools/check_docs.py --mutations`. After reviewing intentional additions, regenerate the URL list with `python tools/check_docs.py --write`. Retain old paths as forwarding pages and old fragments as named anchors.

## Risks

- High (R2). Reference signatures drift from FastAPI. D01 and D02 compare the examples and entries with the running application.
- High (R6). Examples could expose credentials. Run trusted synthetic examples against disposable storage without a live provider.
- Medium. Unlinked concepts and deleted destinations strand readers. D03–D05 cover navigation and historical URLs.

## Checks

| ID | Technique | Passing case | Mutations that must fail | Test | Mutation |
|---|---|---|---|---|---|
| D01 | Execution and contract comparison | Run the local examples on an empty disposable database and compare signatures with FastAPI | Invalid JSON payload, failing Python example, changed signature | `backend/tools/check_docs.py::mutations` (bad payload, bad example, signature) | ✓ 2026-12-15 |
| D02 | Set equality | Match all operations and configuration names exactly once | Missing, duplicate and stale entries | `backend/tools/check_docs.py::mutations` (missing, extra, duplicate) | ✓ 2026-12-15 |
| D03 | Graph traversal | Link each operation mention and each concept in task prose to its home. Link each entry back to Learn. | Plain operation, unlinked concept, missing return link | `backend/tools/check_docs.py::mutations` (operation, concept, return link) | ✓ 2026-12-15 |
| D04 | Resolution | Resolve pages and fragments relative to the source file | Unknown path and unknown fragment | `backend/tools/check_docs.py::mutations` (page, fragment) | ✓ 2026-12-15 |
| D05 | Historical comparison | Retain every published page and heading, including aliases | Remove an alias or a page and regenerate the list | `backend/tools/check_docs.py::mutations` (alias, page deletion) | ✓ 2026-12-15 |

All 13 mutations failed for the intended reason. The checker changes in-memory copies and verifies the clean files first. Run it with a trusted checkout because it executes Python examples.

Use synthetic examples only. Keep the external reader offline.

## Gaps

Extend D01 with wrong server port, missing second task example, changed parameter type and required flag. Extend D03 with an unlinked operation in a heading. Extend D04 with a single-quoted HTML link to a missing page. Add these cases to `backend/tools/check_docs.py::mutations` before closing this review.

# Documentation checks

Run the checker from backend with `python tools/check_docs.py`. Run the negative cases with `python tools/check_docs.py --mutations`. After reviewing intentional additions, regenerate the URL list with `python tools/check_docs.py --write`. Retain old paths as forwarding pages and old fragments as named anchors.

| ID | Technique | Passing case | Mutations that must fail |
|---|---|---|---|
| D01 | Execution and contract comparison | Run the local examples on an empty disposable database and compare signatures with FastAPI | Invalid JSON payload, failing Python example, changed signature |
| D02 | Set equality | Match all operations and configuration names exactly once | Missing, duplicate and stale entries |
| D03 | Graph traversal | Link each operation mention and each concept in task prose to its home. Link each entry back to Learn. | Plain operation, unlinked concept, missing return link |
| D04 | Resolution | Resolve pages and fragments relative to the source file | Unknown path and unknown fragment |
| D05 | Historical comparison | Retain every published page and heading, including aliases | Remove an alias or a page and regenerate the list |

All 13 mutations failed for the intended reason. The checker changes in-memory copies and verifies the clean files first. Run it with a trusted checkout because it executes Python examples.

Use synthetic examples only. Keep the external reader offline.

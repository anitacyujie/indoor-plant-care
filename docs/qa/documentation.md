# Documentation checks

Run the checker from backend with `python tools/check_docs.py`. Run the negative cases with `python tools/check_docs.py --mutations`. After reviewing intentional additions, regenerate the URL list with `python tools/check_docs.py --write`. Retain old paths as forwarding pages and old fragments as named anchors.

## Risks

- High (R13). Reference signatures drift from FastAPI. D01 and D02 compare the examples and entries with the running application.
- High (R6). Examples could expose credentials. Run trusted synthetic examples against disposable storage without a live provider.
- Medium (R13). Unlinked concepts and deleted destinations strand readers. D03–D05 cover navigation and historical URLs.

## Checks

| ID | Technique | Passing case | Mutations that must fail | Test | Mutation |
|---|---|---|---|---|---|
| D01 | Execution and contract comparison | Run the local examples on an empty disposable database and compare signatures with FastAPI | Invalid JSON payload, failing Python example, changed signature, wrong origin for health or guide requests | `backend/tools/check_docs.py::mutations` (bad payload, bad example, signature, type, required, optional body, port, guide origin, missing guide example) | ✓ 2026-12-16 |
| D02 | Set equality | Match all operations and configuration names exactly once | Remove, duplicate or add a complete entry with its contract and Learn link. Require the exact missing, duplicate or extra entry diagnostic. | `backend/tools/check_docs.py::mutations` (missing, extra, duplicate) | ✓ 2026-12-15 |
| D03 | Graph traversal | Link each operation mention and each concept in task prose to its home. Link each entry back to Learn. | Plain operation, unlinked concept, missing return link | `backend/tools/check_docs.py::mutations` (operation, concept, return link, heading) | ✓ 2026-12-15 |
| D04 | Resolution | Resolve pages and fragments relative to the source file | Unknown path and unknown fragment | `backend/tools/check_docs.py::mutations` (page, fragment, HTML) | ✓ 2026-12-15 |
| D05 | Historical comparison | Retain every published page and heading, including aliases | Remove an alias or a page and regenerate the list | `backend/tools/check_docs.py::mutations` (alias, synthetic historical page deletion) and `backend/tests/tools/test_docs_history.py::test_base_check_rejects_removed_url_after_inventory_regeneration` | ✓ 2026-12-15 |
| D06 | Set equality | Compare both manual unit lists with the Product schema | Missing pump, extra kg, new oz in code, misspelled fl_oz and missing qt | `backend/tests/tools/test_documented_units.py::test_product_units_match_schema` and `backend/tests/tools/test_documented_units.py::test_unit_drift_is_rejected` | ✓ 2026-12-15 |

D01 changes the guide request to an unrelated HTTPS origin and requires `wrong-origin` before dispatch. Disabling the guide check in memory produced a sign-in error instead and failed the mutation check. Restoring the check rejected the changed origin and the original example passed.

All 21 mutations failed for the intended reason. The checker changes in-memory copies and verifies the clean files first. Run it with a trusted checkout because it executes Python examples.

Use synthetic examples only. Keep the external reader offline.

## Gaps

D02 rechecked on 2026-12-15. Disabling the missing and duplicate checks individually let the respective fixture survive. Disabling the extra check produced an unexpected lookup error. All three runs failed as required. Restoring the checks produced the three exact diagnostic codes.

D01 caught the optional request body after an initial miss. D05 runs a second, independent matrix in CI. Each temporary Git repository starts with either Markdown alone or a tracked URL inventory. Remove a page or an alias, regenerate the list and verify that checking against the original tree rejects the missing URL. All four cases passed on 2026-12-15. Disabling base loading in memory caused each case to fail because no exception was raised.

On 2026-12-15, the original checker missed six independent mutations. D01 now rejects the wrong port, a missing second task example, a changed path parameter type and a changed required flag. D03 rejects an unlinked operation in a heading. D04 rejects a missing destination in a single-quoted HTML attribute. The original documents and OpenAPI definition remain unchanged after each case.

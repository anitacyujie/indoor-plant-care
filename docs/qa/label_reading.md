# Test plan: Label reading (AI 1)

Live scanning is deferred. [Ticket #3](https://github.com/anitacyujie/indoor-plant-care/issues/3) preserves draft behavior before manual registration changes. #7 (T05) left drafts unchanged: they keep their own copy of the product shape from before T05, and LR-02 through LR-04 pass unchanged. A complete synthetic label yields a draft. Missing expected fertilizer NPK and missing or incomplete directions still produce actionable warnings. Check [W27](workspace.md) separately in both installations.

Feature doc: [`docs/product.md` §5](../product.md#5-ai-draft-from-a-label-photo). Code: `backend/app/label_reading/`. Tests: `backend/tests/label_reading/`.

## Goal

A label photo becomes a product **draft** that is never saved by itself, never contains a value the label does not show, and tells the user exactly what to fill in. Every failure of the model or its API becomes a clear status code, and every call's cost and latency is recorded.

There are two kinds of checks, with different jobs:
- **Unit tests** (fake Claude client, no network, no cost) check the code: the request, the error mapping, the cost, and how an extraction becomes a draft.
- **The deferred eval** (real model, run by hand) checks the model: how often each field is read correctly from real photos, by prompt version and model.

## Scope

In: `LabelExtraction`, `draft_from_extraction`, `read_label` (request, response handling, errors, cost, logging), `POST /products/draft`, with the live eval deferred.
Out: saving the confirmed draft (that is `POST /products`, see [`products.md`](products.md)); the UI.

## Risks

R14 unintended provider access, R3 the model fills in a value the label does not show, R7 an external failure becomes a 500 or a wrong draft, plus:
- **R3a** the image or the API key ends up in logs.
- **R3b** a large or wrong file costs a model call.

## Rules and tests

Files: **X** `test_label_drafts.py`, **R** `test_label_reader.py`, **A** `test_product_draft_api.py`.

### Extraction to draft

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| LR-01 | The extraction schema is closed (no unknown fields) and every field is required, so it works as structured output | — | | X::test_extraction_schema_is_closed_and_fully_required, X::test_extraction_rejects_unknown_fields | pre-QA |
| LR-02 | A complete label gives a draft ready to save, with no problems | — | fertilizer; additive without NPK | X::test_complete_label_gives_a_draft_ready_to_save, X::test_additive_without_npk_gives_a_draft_ready_to_save | pre-QA |
| LR-03 | Every empty field becomes a problem at its location; nothing is filled in | equivalence | brand, name, type; n, p, k; basis; amount, amount_unit, water_volume, water_unit; frequency; interval days; application | X::test_missing_top_level_field_is_a_problem, X::test_unreadable_npk_value_is_a_problem, X::test_missing_basis_is_a_problem, X::test_missing_dose_field_is_a_problem, X::test_missing_frequency_is_a_problem, X::test_interval_without_days_is_a_problem, X::test_missing_application_is_a_problem | pre-QA |
| LR-04 | Report each missing label detail independently | decision table | missing fertilizer NPK at `product`; empty directions at `label_directions`; both together; several unnamed directions at `product` with and without NPK | X::test_fertilizer_without_npk_is_a_product_level_problem, X::test_several_unnamed_directions_are_a_product_level_problem, X::test_label_without_directions_is_a_problem, X::test_missing_npk_and_directions_are_both_reported, X::test_missing_npk_and_unnamed_directions_are_both_reported | ✓ 2026-12-15 |
| LR-05 | All problems are reported at once | — | | X::test_several_problems_are_all_reported | pre-QA |
| LR-06 | Values come through exactly; too many decimals are reported, not rounded | boundary | 3 decimal places | X::test_npk_values_come_through_exactly, X::test_value_with_three_decimals_is_reported_not_rounded | ✓ 2026-12-10 |
| LR-07 | Each field maps to its product field | — | application, interval, as_needed, details, use | X::test_application_is_mapped, X::test_interval_frequency_is_mapped, X::test_as_needed_frequency_is_mapped, X::test_details_are_mapped, X::test_named_directions_keep_their_use | pre-QA |
| LR-08 | Empty notes and details become `""` (optional, not a problem) | — | | X::test_missing_notes_become_empty, X::test_missing_details_become_empty | pre-QA |
| LR-09 | `uncertain_fields`, `lower_end_fields`, and skipped directions are shown but do not block a ready draft | — | | X::test_uncertain_fields_do_not_block_a_ready_draft, X::test_lower_end_and_skipped_directions_do_not_block_a_ready_draft | pre-QA |
| LR-10 | A skipped direction's reason is `outdoor`, `equipment`, or `other` | equivalence | each reason; `foliar`, `hydroponic`, `Outdoor`, null | X::test_skipped_direction_accepts_each_reason, X::test_skipped_direction_rejects_unknown_reason | pre-QA |
| LR-11 | The extraction is returned unchanged, to prefill the form | — | | X::test_extraction_is_returned_unchanged | pre-QA |

### Calling the model

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| LR-20 | The request sends the image, the instructions, and the extraction schema as the output format | — | | R::test_request_sends_the_image_and_the_instructions, R::test_request_asks_for_the_extraction_schema | pre-QA |
| LR-21 | The model is the configured one by default, or the one given; fallback is opted into | — | | R::test_request_defaults_to_the_configured_model, R::test_request_uses_the_given_model, R::test_request_opts_into_fallback | pre-QA |
| LR-22 | The client is created once | — | | R::test_client_is_created_once | pre-QA |
| LR-23 | A valid answer gives the extraction; the text block may follow other blocks | — | | R::test_returns_the_extraction, R::test_text_is_found_after_other_blocks | pre-QA |
| LR-24 | A refusal → `LabelRefused` → 422 | — | | R::test_refusal_raises_label_refused; A::test_refusal_returns_422 | pre-QA |
| LR-25 | An unusable answer (cut off, no text, wrong shape) → `LabelReadFailed` → 502 | equivalence | cut off; no text; not JSON, missing fields, unknown field | R::test_cut_off_answer_fails, R::test_answer_without_text_fails, R::test_answer_of_the_wrong_shape_fails; A::test_unusable_answer_returns_502 | pre-QA |
| LR-26 | A busy or unreachable API is retryable; a rejected request is not; both → 503 | equivalence | rate limit, server error, overloaded, unavailable, connection, timeout; bad key, billing, permission, unknown model, bad request | R::test_busy_or_unreachable_api_is_retryable, R::test_rejected_request_is_not_retryable; A::test_unavailable_model_returns_503 | pre-QA |
| LR-27 | Every call records model requested and served, fallback, prompt version, tokens, latency, and cost | — | | R::test_records_the_call, R::test_fallback_is_recorded_and_priced_at_the_serving_model; A::test_response_includes_the_call | pre-QA |
| LR-28 | Cost uses each model's price, input and output separately; an unknown model gets no cost (not a wrong one) | equivalence | each priced model; unknown | R::test_cost_uses_each_models_price, R::test_cost_weighs_input_and_output_separately, R::test_unknown_model_gets_no_cost | pre-QA |
| LR-29 | Each call logs usage but never the image | — | | R::test_each_call_logs_usage_but_not_the_image | pre-QA |
| LR-30 | The size limit still fits the API after base64 | boundary | | R::test_size_limit_fits_the_api_after_base64 | pre-QA |

### The endpoint

| ID | Rule | Technique | Cases | Tests | Mutation |
|---|---|---|---|---|---|
| LR-40 | Nothing is saved | — | | A::test_draft_does_not_save_the_product | pre-QA |
| LR-41 | The photo reaches the model unchanged | — | | A::test_photo_reaches_the_model_unchanged | pre-QA |
| LR-42 | Format comes from the file's content, not the declared type; JPEG, PNG, GIF, WebP are accepted | equivalence | png, jpeg, gif89a, gif87a, webp | A::test_each_supported_format_is_sent_with_its_media_type, A::test_format_is_taken_from_the_content_not_the_declared_type | pre-QA |
| LR-43 | Another file type → 415 without calling the model | equivalence | text, pdf, wav, empty | A::test_unsupported_file_returns_415_without_calling_the_model | pre-QA |
| LR-44 | A photo over the limit → 413 without calling the model; exactly at the limit is accepted | boundary | limit, limit + 1 | A::test_oversized_photo_returns_413_without_calling_the_model, A::test_photo_at_the_size_limit_is_accepted | pre-QA |
| LR-45 | No photo → 422 | — | | A::test_missing_photo_returns_422 | pre-QA |
| LR-46 | The response has the draft, its problems, ranges and skipped directions, and the call | — | complete; incomplete | A::test_complete_label_gives_a_draft_ready_to_save, A::test_incomplete_label_gives_a_draft_with_problems, A::test_draft_tells_which_values_were_ranges_and_what_was_skipped | pre-QA |

### Model behaviour (checked by the eval only)

These are instructions in the prompt. A unit test can only check that the prompt is sent, not that the model follows it, so the eval measures them.

| ID | Rule | How the eval checks it |
|---|---|---|
| LR-E1 | Read only what the label shows; leave unreadable or missing fields empty | Expected answer has `null` there; a filled value counts as wrong |
| LR-E2 | Indoor directions (soil, hydroponic, foliar) go in `label_directions`; outdoor and equipment ones in `skipped_directions` with a reason | Per-direction match, including the skip reason |
| LR-E3 | No printed frequency: hydroponic → `every_watering`, foliar → `as_needed`, otherwise empty | Frequency field per direction |
| LR-E4 | No heading → `soil`, listed in `uncertain_fields` | Application field and `uncertain_fields` |
| LR-E5 | A range is filled with the lower dose and the longer interval, listed in `lower_end_fields` | Value and `lower_end_fields` |

## Gaps

LR-02–04: with manual NPK and direction requirements temporarily relaxed, all 114 reader tests passed using synthetic inputs and fake clients. Disabling either draft check separately then failed the combined omission case. Disabling direction naming checks also failed the combined NPK and unnamed directions case. All mutations were restored. T05 (#7) changed manual registration without changing drafts; these cases still pass.

- **Eval set (LR-E1 to LR-E5):** deferred beyond v0.1. Each eval case needs a photo, an owner-checked expected extraction, and per-field scoring; each run records prompt version, model, accuracy, cost, and latency. It gets its own section in this plan when it is designed.

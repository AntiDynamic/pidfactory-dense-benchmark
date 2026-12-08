# Six-model exploratory comparison

This report is rebuilt from the preserved raw responses for six model configurations on the same frozen 24-request package in each of three evidence conditions. The 72 requests per model are 24 image+question, 24 question-only and 24 textual-graph+question. The six runs total 432 requests. Smoke runs are excluded.

The benchmark contains only four underlying graph families; question variants and family states are correlated. These are exploratory development observations, not a broad estimate of model visual reasoning. Independent review is pending.

## Scoring

Strict accuracy uses the original response parser and frozen answer contract. Semantic accuracy additionally accepts only unambiguous, explicit Boolean equivalents from invalid responses (exact JSON Boolean strings, exact YES/NO, or the frozen unquoted Boolean object form). It does not reinterpret prose. Both denominators remain all 24 assigned requests. The strict status counts preserve invalid responses and abstentions.

The raw-consistency and answer-preserving measures are distinct: consistency means the normalized response did not change across a certified answer-preserving pair; correctness requires both responses in that pair to match the reference. Pivotal accuracy requires both answers in a pivotal pair to be correct.

## Scores by condition

| Model | Condition | Strict | Semantic | Complete families | Pivotal pairs | Semantic response distribution |
|---|---|---:|---:|---:|---:|---|
| Qwen3-VL-2B | image_question | 0/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Qwen3-VL-2B | question_only | 0/24 | 14/24 | 0/4 | 0/14 | false 4, true 20 |
| Qwen3-VL-2B | graph_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Qwen3-VL-4B | image_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Qwen3-VL-4B | question_only | 0/24 | 0/24 | 0/4 | 0/14 | no normalized Boolean responses |
| Qwen3-VL-4B | graph_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Qwen3-VL-8B | image_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Qwen3-VL-8B | question_only | 12/24 | 12/24 | 0/4 | 0/14 | false 24 |
| Qwen3-VL-8B | graph_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| SmolVLM2-2.2B | image_question | 0/24 | 12/24 | 0/4 | 0/14 | false 2, true 22 |
| SmolVLM2-2.2B | question_only | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| SmolVLM2-2.2B | graph_question | 1/24 | 12/24 | 0/4 | 0/14 | true 24 |
| Phi-3.5-Vision | image_question | 14/24 | 14/24 | 0/4 | 0/14 | false 20, true 4 |
| Phi-3.5-Vision | question_only | 12/24 | 12/24 | 0/4 | 0/14 | false 24 |
| Phi-3.5-Vision | graph_question | 12/24 | 12/24 | 0/4 | 0/14 | false 24 |
| InternVL3.5-8B | image_question | 12/24 | 12/24 | 0/4 | 0/14 | true 24 |
| InternVL3.5-8B | question_only | 12/24 | 12/24 | 0/4 | 0/14 | false 24 |
| InternVL3.5-8B | graph_question | 12/24 | 12/24 | 0/4 | 1/14 | false 2, true 22 |

## Correction to prior summary

Scoring the raw Qwen3-VL-2B question-only records against the owner key confirms 14/24 semantic accuracy (58.3%) and 0/24 strict accuracy due to response-format violations. Historical artifacts remain unchanged.

## Files

- `summary.json`: request-level aggregate metrics, run revisions, processor/runtime metadata and source raw-file hashes.
- `comparison.png` and `comparison.svg`: strict and semantic accuracy by condition.

Rebuild with `uv run python scripts/build_six_model_comparison.py --owner-key runs/family_inference_inputs_v1_owner_key.json --out docs/evidence/model_comparison_reproduction` (choose a new output directory).

`summary.json` contains no owner key or expected answers. Reproduction requires the local private owner-key file and the preserved raw prediction files; do not upload that key.

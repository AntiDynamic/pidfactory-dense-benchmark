# Qwen3-VL-2B response-format and graph-representation probe

Exploratory real inference on a free Google Colab CPU runtime. This is a matched response-format study over 12 pre-existing diagnostic graph tasks, not a new independent 72-task dataset. Each task was evaluated using three text graph encodings (directed edge list, adjacency list, typed graph JSON) and two response contracts (plain YES/NO and randomized multiple choice). No image requests were included in this run; image/Boolean-JSON answers for these same 12 tasks are available in the companion run `qwen3vl2b_colab_cpu_balanced12_v1/`.

## Run contract

- Model: `Qwen/Qwen3-VL-2B-Instruct`, revision `89644892e4d85e24eaac8bacfd4f463576704203`.
- Runtime: Google Colab CPU, PyTorch 2.14.1+cpu, Transformers 4.57.1, FP32, no quantization, 64 generated-token cap.
- Requests: 72 first-attempt outputs; 12 underlying graph tasks; three text representations × two response formats.
- Model-facing inputs and output package SHA-256: `b50edbda223cbaa2cacf23bcd9dd7e53193fa80d390a5def51b151598bf68d0c`.
- No oracle answers or private owner key were present in the Colab runtime. The owner key was used locally only for scoring.
- No runtime errors; preserve all invalid and incomplete responses. No correctness retries.

## Results

| Response contract | Assigned | Semantically answered | Semantic correct | Strict valid | Strict correct |
|---|---:|---:|---:|---:|---:|
| `plain_yes_no` | 36 | 27 | 24 (66.7% of assigned) | 27 | 24 (66.7% of assigned) |
| `randomized_multiple_choice` | 36 | 30 | 23 (63.9% of assigned) | 2 | 1 (2.8% of assigned) |

Semantic normalization is a supplementary analysis: for multiple-choice output, an exact label optionally followed by a matching YES/NO (for example `A. YES`) is mapped through that request’s randomized choice map. A conflicting label and stated answer, explanatory prose, or other output is not normalized. Such responses remain strict-format invalid.

### By representation and response format

| Evidence encoding | Format | Semantic correct / assigned | Answered | Strict correct / assigned | Strict valid |
|---|---|---:|---:|---:|---:|
| `adjacency_list` | `plain_yes_no` | 6/12 | 7/12 | 6/12 | 7/12 |
| `adjacency_list` | `randomized_multiple_choice` | 7/12 | 8/12 | 0/12 | 0/12 |
| `directed_edge_list` | `plain_yes_no` | 8/12 | 8/12 | 8/12 | 8/12 |
| `directed_edge_list` | `randomized_multiple_choice` | 8/12 | 10/12 | 0/12 | 0/12 |
| `typed_graph_json` | `plain_yes_no` | 10/12 | 12/12 | 10/12 | 12/12 |
| `typed_graph_json` | `randomized_multiple_choice` | 8/12 | 12/12 | 1/12 | 2/12 |

### Observed pattern

Across the 36 plain YES/NO requests, semantic accuracy was 24/36 (66.7%) and strict validity was 27/36 (75.0%). Across the 36 randomized multiple-choice requests, semantic accuracy was 23/36 (63.9%) but strict validity was 2/36 (5.6%). The multiple-choice outputs often included an option label plus its text, which the strict one-letter contract rejects; the explicit semantic mapping recovers only internally consistent exact forms. This is strong evidence of response-contract sensitivity in this run, not evidence that multiple-choice reasoning was equally well expressed or that the task difficulty was equivalent for every format.

Representation-level results were mixed on these same tasks: typed graph JSON had 18/24 semantic-correct responses (75.0%), directed edge lists 16/24 (66.7%), and adjacency lists 13/24 (54.2%). These are repeated measures over 12 graph tasks, so request counts are not independent sample counts. They do not establish a general ranking of encodings.

No global positive-answer collapse appeared in this run: semantic answers were 24 True and 33 False, with 15 unparsed/abstaining outputs. This differs from the historical InternVL image-condition pattern, but this is one model on a small matched diagnostic subset and does not resolve the prior cross-model result. The earlier prose in this report transposed the True and False totals; this corrected count is computed from the preserved scored rows.

The longest invalid responses occurred on some four-hop, alternative-route and interacting-constraint multiple-choice prompts and included explanatory text. The run used a 64-token cap; output truncation is a possible confound, but finish reasons/token exhaustion were not recorded, so it is not established.

## Files

- `raw_outputs.jsonl`: genuine raw first-attempt model responses.
- `predictions.jsonl`: local scored records; owner-key-derived fields are explicitly marked local-score-only.
- `model_facing_inputs/`: frozen answer-free request subset and manifest.
- `metadata.json`: model revision and runtime configuration.
- `summary.json`: strict and supplementary semantic metrics.
- `comparison.png` / `comparison.svg`: generated score chart.

Reproduce local scoring (the owner key remains local):

```bash
uv run python scripts/score_response_collapse_run.py \
  --requests docs/evidence/response_collapse_diagnostic_v1/qwen3vl2b_colab_cpu_format_comparison_v1/model_facing_inputs/requests.jsonl \
  --raw-outputs docs/evidence/response_collapse_diagnostic_v1/qwen3vl2b_colab_cpu_format_comparison_v1/raw_outputs.jsonl \
  --owner-key runs/response_collapse_diagnostic_v1_owner_key.private.json \
  --metadata docs/evidence/response_collapse_diagnostic_v1/qwen3vl2b_colab_cpu_format_comparison_v1/metadata.json \
  --out /tmp/pidfactory-format-rescore
```

This is exploratory development evidence from one small model configuration on CPU. The set has 12 underlying graph tasks, contains no image requests in this format run, and has not received independent human review. It is not a final benchmark result.


Corrected, missing-safe rescoring is preserved separately in [`scoring_v2/`](scoring_v2/README.md); the original score files remain unchanged.

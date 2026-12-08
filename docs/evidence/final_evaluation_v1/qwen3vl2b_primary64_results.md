# Qwen3-VL-2B-Instruct on the primary 64

## Result

The frozen primary set received 64 genuine responses from
`Qwen/Qwen3-VL-2B-Instruct`, revision
`89644892e4d85e24eaac8bacfd4f463576704203`.

| Measure | Result |
| --- | ---: |
| Requests | 64 |
| Successful responses | 64/64 |
| Missing / infrastructure failures | 0 / 0 |
| Semantic correctness | 40/64 (62.5%) |
| Strict exact correctness | 40/64 (62.5%) |
| Exact response-schema compliance | 58/64 (90.6%) |

Semantic and strict answer accuracy coincide on this run. Six integer-answer
responses did not conform to the requested exact response form; they produced
long explanations and reached the 48-token generation cap. Boolean and tag
answers all matched the exact response form. The scorer does not award
correctness to unparsable or missing responses.

## Capability groups

The capability labels describe the selected question families; each group has
only eight items, so these are descriptive pilot results rather than stable
capability rankings.

| Capability label | Correct | Accuracy |
| --- | ---: | ---: |
| Branch reasoning | 5/8 | 62.5% |
| Constrained reachability | 5/8 | 62.5% |
| Crossing/junction discrimination | 3/8 | 37.5% |
| Direct connectivity | 4/8 | 50.0% |
| Directional reasoning | 3/8 | 37.5% |
| Line-type discrimination | 7/8 | 87.5% |
| Symbol recognition | 6/8 | 75.0% |
| Text recognition | 7/8 | 87.5% |

By the inherited split, development was 27/48 (56.25%) and holdout was 13/16
(81.25%). The holdout contains only two questions per capability group, was not
independently human-validated, and has documented typed-topology overlap with
development. Do not interpret this difference as evidence of generalization.

## Runtime and provenance

- Runtime: authorized Colab CPU, 2 CPUs, float32, no quantization, CUDA
  unavailable.
- Transformers 4.57.1; PyTorch 2.14.1+cpu.
- Processor pixel range 50,176–1,048,576; deterministic decoding; 48-token
  output cap.
- Per-request latency mean 173,531 ms, median 170,089 ms, range 164,469–211,829
  ms; summed request latency was 11,105,965 ms.
- Frozen request SHA-256:
  `84dbe6812c474efb5d4578a084b5453555df791e428b2a76eecf23e8e45d954d`.
- Raw response JSONL and metadata, plus per-request scored records, are kept
  under ignored/private `runs/final_evaluation_v1/`. The model-facing package
  contains no answer key.

Reproduce scoring with the private owner key:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/final_evaluation_v1/qwen3vl2b_primary64_responses.jsonl \
  --model-id Qwen/Qwen3-VL-2B-Instruct@89644892e4d85e24eaac8bacfd4f463576704203 \
  --out runs/final_evaluation_v1/qwen3vl2b_primary64_score
```

## Limits

This is one model configuration on the foundational image set. Historical
evaluations of six other configurations used a different, much smaller task
set and cannot be ranked against this result. The primary set is sourced from
the development benchmark, includes known topology overlap across its split,
and does not include the advanced counterfactual or certified
evidence-sufficiency tasks. No causal claim about a model's internal reasoning
follows from these scores. Independent human review remains pending.

# Qwen3-VL-2B balanced response-collapse probe

## Run

Colab execution completed on a free CPU runtime with 48 genuine requests across 12 independently seeded graph tasks. The model was `Qwen/Qwen3-VL-2B-Instruct`, revision `89644892e4d85e24eaac8bacfd4f463576704203`, Transformers 4.57.1, PyTorch 2.14.1+cpu, FP32, no quantization. The frozen subset has two tasks per reasoning level (one reference-positive and one reference-negative), crossed with image, directed-edge-list, adjacency-list and typed-graph evidence. Every request is an independent conversation and uses the frozen deterministic decode settings.

## Results

- Semantic accuracy: **35/48**.
- Strict exact-format accuracy: **26/48**; **36/48** responses met the JSON contract.
- Semantic accuracy by evidence: image **9/12**, directed edge list **9/12**, adjacency list **7/12**, typed graph JSON **10/12**.
- Complete four-representation agreement: **9/12** tasks.
- Complete four-representation correctness: **7/12** tasks.

## Exploratory observations

- The earlier all-true response pattern did not recur on this probe. All 24 responses to the six reference-negative task instances were false and correct; on the six positive instances, 11/24 representation-specific responses were correct. This is a small, answer-balanced development probe and does not establish a general answer prior.
- The isolated arrow-direction pair was answered correctly in every representation. This suggests the earlier intervention-family failures are not explained by inability to read every arrow.
- For one positive direct-connectivity task, all four encodings produced false although the textual edge list explicitly contains `IN → E`. For one positive interacting-constraints task, all four encodings produced false although the edge list contains the permitted route through the required component. These examples are consistent with errors in direct-link interpretation and constraint integration; output alone cannot identify the cause.
- Representation differences appeared on three tasks: adjacency-list responses differed from other encodings on one two-hop and one four-hop positive task, and typed-graph JSON was the only correct encoding for one alternative-route positive task. This is observable representation sensitivity in a tiny sample, not a causal estimate.
- Every image response used a Markdown code fence around JSON. Therefore image strict-format accuracy was **0/12**, while image semantic accuracy was **9/12**. The graph-text responses followed the exact JSON contract.

Image-processing records include native dimensions and processor grid/token shapes in `predictions.jsonl` and `metadata.json`. The 1600×1000 source images were represented as a 50×80 image grid (4000 visual patches); image-request latency averaged about 173 seconds on this two-vCPU CPU runtime. Markdown-fenced JSON is invalid under the exact contract and is scored separately for semantic content.

This is a small exploratory subset (two graph tasks per level, one model) and cannot estimate broad performance or identify the cause of historical intervention-family failures. The 48 conditions are clustered on 12 graph tasks and must not be treated as 48 independent graph observations. The private owner key was used only locally after inference. The 2B weights were loaded on the ephemeral Colab CPU; this run is not directly comparable with earlier GPU evaluations.

## Reproduction

`model_facing_inputs/` contains the answer-free subset and its images. Rebuild the embedded Colab CLI script and run it with:

```bash
uv run python scripts/prepare_colab_run.py \
  --runner scripts/run_response_collapse_colab.py \
  --package docs/evidence/response_collapse_diagnostic_v1/qwen3vl2b_colab_cpu_balanced12_v1/model_facing_inputs \
  --source-commit 1be055a --out /tmp/pidfactory_qwen_smoke.py --allow-cpu --limit 48
colab run --timeout 0 /tmp/pidfactory_qwen_smoke.py
```

Score the retrieved raw records locally with `scripts/score_response_collapse_run.py` and the local ignored owner-key file. Do not upload that key.


Corrected, missing-safe rescoring is preserved separately in [`scoring_v2/`](scoring_v2/README.md); the original score files remain unchanged.

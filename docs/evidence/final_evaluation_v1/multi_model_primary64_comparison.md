# Five-model comparison on the frozen primary 64

## Summary

All five configurations received the same 64 question records, the same PNG
bytes, and the same prompt/response instructions. The primary request SHA-256 is
`84dbe6812c474efb5d4578a084b5453555df791e428b2a76eecf23e8e45d954d`.

| Model | Strict correct | Semantic correct | Exact-format responses | Valid / infra failures |
| --- | ---: | ---: | ---: | ---: |
| Qwen3-VL-2B-Instruct | 40/64 (62.5%) | 40/64 (62.5%) | 58/64 (90.6%) | 64 / 0 |
| InternVL3.5-8B-Instruct | 43/64 (67.2%) | 47/64 (73.4%) | 53/64 (82.8%) | 64 / 0 |
| SmolVLM2-2.2B-Instruct | 20/64 (31.3%) | 27/64 (42.2%) | 51/64 (79.7%) | 64 / 0 |
| Gemma 4 E2B-it | 32/64 (50.0%) | 32/64 (50.0%) | 64/64 (100%) | 64 / 0 |
| Gemma 4 E4B-it | 47/64 (73.4%) | 47/64 (73.4%) | 64/64 (100%) | 64 / 0 |

Strict scoring requires the response to equal the expected answer exactly.
Semantic scoring accepts a single unambiguous answer token under the frozen
parser. Exact-format counts measure whether the whole response has the
requested Boolean, integer, or tag form, whether correct or incorrect. They
are distinct from answer accuracy.

## Five-model per-request outcomes

| Number of models semantically correct | Requests |
| ---: | ---: |
| 1 | 6 |
| 2 | 18 |
| 3 | 17 |
| 4 | 15 |
| 5 | 8 |

This is a descriptive paired result on one small development-derived sample;
it is not a significance claim or stable model ranking.

## Capability groups

Each group contains eight questions. Treat these as descriptive pilot
observations, not precise capability estimates.

| Capability label | Qwen3-VL-2B | InternVL3.5-8B | SmolVLM2-2.2B | Gemma 4 E2B | Gemma 4 E4B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Branch reasoning | 5/8 | 7/8 | 7/8 | 5/8 | 8/8 |
| Constrained reachability | 5/8 | 5/8 | 3/8 | 5/8 | 2/8 |
| Crossing/junction discrimination | 3/8 | 3/8 | 5/8 | 2/8 | 5/8 |
| Direct connectivity | 4/8 | 4/8 | 4/8 | 4/8 | 8/8 |
| Directional reasoning | 3/8 | 7/8 | 3/8 | 3/8 | 4/8 |
| Line-type discrimination | 7/8 | 5/8 | 2/8 | 2/8 | 8/8 |
| Symbol recognition | 6/8 | 8/8 | 0/8 | 4/8 | 4/8 |
| Text recognition | 7/8 | 8/8 | 3/8 | 7/8 | 8/8 |

By the inherited split, Qwen scored 27/48 on development and 13/16 on
holdout; InternVL scored 34/48 and 13/16; SmolVLM2 scored 21/48 and 6/16.
The holdout has only two questions per capability, was not independently
human-reviewed, and has known typed-topology overlap with development. These
scores do not establish unseen-topology generalization.

## Model and preprocessing records

### Qwen3-VL-2B-Instruct

- Revision `89644892e4d85e24eaac8bacfd4f463576704203`.
- Colab CPU, PyTorch 2.14.1+cpu, Transformers 4.57.1, float32, no
  quantization.
- Dynamic processor cap 1,048,576 pixels; deterministic decoding; 48 new-token
  cap.
- Mean request latency 173,531 ms; summed request latency about 3.09 hours.

### InternVL3.5-8B-Instruct

- Revision `27506812aa9914804018996329e895977ee2d0c8`.
- Private Kaggle GPU kernel `adityagayal/pidfactory-primary64-internvl35-v1`,
  version 2; private answer-free dataset
  `adityagayal/pidfactory-primary64-eval-v1`.
- Runtime reported two Tesla T4 devices (15.6 GB each), PyTorch 2.11.0+cu130,
  Transformers 4.57.1, Accelerate 1.15.0, float16, no quantization.
- Model-specific dynamic 448-pixel tiling, up to four grid tiles plus thumbnail;
  deterministic decoding; 48 new-token cap.
- Mean request latency 1,543 ms; summed request latency 98.7 seconds. Kernel
  wall time including setup/model loading was about five minutes.

### SmolVLM2-2.2B-Instruct

- Revision `be92141c8d0ceb98596a923c308ac2bbb4a7c466`.
- Private Kaggle GPU kernel `adityagayal/pidfactory-primary64-smolvlm2-v1`.
- Runtime reported two Tesla T4 devices (15.6 GB each), PyTorch 2.11.0+cu130,
  Transformers 4.57.1, Accelerate 1.15.0, float16, no quantization.
- Native image splitting/resizing, deterministic decoding, 48 new-token cap.
  Runtime metadata verified the same request-package hash and all 64 request
  and image fingerprints.
- 64/64 successful responses. Mean latency 1,251.5 ms; summed latency 80.1 s.

### Gemma 4 E2B-it

- Revision `4adf15748de9e1a0097b6274cee9c15836c41c37`; Kaggle model source
  `google/gemma-4/transformers/gemma-4-e2b-it/1`.
- Private Kaggle kernel `adityagayal/pidfactory-gemma-4-e2b-primary64-v1`.
- Runtime: two Tesla T4 GPUs (15.6 GB each), PyTorch 2.11.0+cu130,
  Transformers 5.20.0, Accelerate 1.15.0, float16, no quantization.
- Native image processing with a 560 soft-token budget; deterministic decoding,
  48-token cap. All 64 responses were valid and exactly formatted. Mean request
  latency 1,249.8 ms; summed latency 80.0 s.
- Raw responses and runtime files:
  `runs/kaggle_primary64_gemma4_v2/e2b-full-v1/output/`.

### Gemma 4 E4B-it

- Revision `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c`; Kaggle model source
  `google/gemma-4/transformers/gemma-4-e4b-it/1`.
- Private Kaggle kernel `adityagayal/pidfactory-gemma-4-e4b-primary64-v1`.
- Runtime: two Tesla T4 GPUs (15.6 GB each), PyTorch 2.11.0+cu130,
  Transformers 5.20.0, Accelerate 1.15.0, float16, no quantization.
- Native image processing with a 560 soft-token budget; deterministic decoding,
  48-token cap. All 64 responses were valid and exactly formatted. Mean request
  latency 1,570.6 ms; summed latency 100.5 s.
- Raw responses and runtime files:
  `runs/kaggle_primary64_gemma4_v2/e4b-full-v1/output/`.

The Gemma 4 adapter parses the model's control tokens to retain the final
user-facing answer and does not persist a thought channel. Official
[E2B](https://huggingface.co/google/gemma-4-E2B-it) and
[E4B](https://huggingface.co/google/gemma-4-E4B-it) model cards describe image
input; the [Transformers guide](https://huggingface.co/docs/transformers/model_doc/gemma4)
documents the response markers and image-token budget.

All runs persisted raw text and request fingerprints. The scorer verified all
64 IDs and the request/package hashes. Full per-request outputs and runtime
metadata remain in the ignored/private `runs/` tree.

## Interpretation and limitations

- InternVL and Gemma 4 E4B tied at 47/64, followed by Qwen (40/64), Gemma 4
  E2B (32/64), and SmolVLM2 (27/64) on this set. This is a descriptive ordering
  on a small, development-derived sample, not a stable or general model ranking.
- SmolVLM2 scored 0/8 on symbol recognition and 2/8 on line-type
  discrimination. Cells of eight examples are too small for strong capability
  claims.
- All five produced 64 successful responses with no infrastructure failures.
  Exact-format compliance is computed from raw responses under the frozen
  answer contract and is separate from answer accuracy.
- The task set is selected from the foundational development dataset, not an
  independently human-validated test set. The inherited holdout is small and
  has typed-topology overlap. The capability names do not imply that each task
  isolates only one internal model ability.
- Six historical model configurations were evaluated on a different 24-task
  dataset and are not included in this same-set comparison. No causal claim
  about internal model reasoning is made.

## Reproduction

Qwen score import:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/final_evaluation_v1/qwen3vl2b_primary64_responses.jsonl \
  --model-id Qwen/Qwen3-VL-2B-Instruct@89644892e4d85e24eaac8bacfd4f463576704203 \
  --out runs/final_evaluation_v1/qwen3vl2b_primary64_score
```

InternVL score import:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/kaggle_primary64_internvl_v1/output/pidfactory_primary64_internvl35/responses.jsonl \
  --model-id OpenGVLab/InternVL3_5-8B-Instruct@27506812aa9914804018996329e895977ee2d0c8 \
  --out runs/final_evaluation_v1/internvl35_primary64_score
```

SmolVLM2 score import:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/kaggle_primary64_smol_v1/output/pidfactory_primary64_smol2/responses.jsonl \
  --model-id HuggingFaceTB/SmolVLM2-2.2B-Instruct@be92141c8d0ceb98596a923c308ac2bbb4a7c466 \
  --out runs/final_evaluation_v1/smol2_primary64_score
```

Gemma 4 E2B score import:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/kaggle_primary64_gemma4_v2/e2b-full-v1/output/pidfactory_primary64_gemma4_v2/gemma4_e2b/responses.jsonl \
  --model-id google/gemma-4-E2B-it@4adf15748de9e1a0097b6274cee9c15836c41c37 \
  --out runs/final_evaluation_v1/gemma4_e2b_primary64_score
```

Gemma 4 E4B score import:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/kaggle_primary64_gemma4_v2/e4b-full-v1/output/pidfactory_primary64_gemma4_v2/gemma4_e4b/responses.jsonl \
  --model-id google/gemma-4-E4B-it@4ecc2ba63bcac23ba4a767fc87025b1450f84c9c \
  --out runs/final_evaluation_v1/gemma4_e4b_primary64_score
```

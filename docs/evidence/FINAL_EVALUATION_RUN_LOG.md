# Final evaluation run log

## Frozen request sets

- Primary benchmark: 64 answer-free image questions, 8 per capability group,
  48 development and 16 holdout. Request SHA-256:
  `84dbe6812c474efb5d4578a084b5453555df791e428b2a76eecf23e8e45d954d`.
- CAD appearance controls: 22 requests in 11 validated paired appearances.
- Industrial CAD probe: one supplementary request. It is not part of the
  balanced primary score.
- Primary image/contact sheet:
  `docs/evidence/final_evaluation_v1/primary/complexity_gallery.png`.
- CAD appearance contact sheet:
  `docs/evidence/final_evaluation_v1/cad_style_controls_frozen_contact_sheet.png`.

## Qwen3-VL-2B primary run

This is a genuine inference run on an authorized Colab CPU runtime, not a
prepared-package count or an oracle prediction.

- Model: `Qwen/Qwen3-VL-2B-Instruct`
- Revision: `89644892e4d85e24eaac8bacfd4f463576704203`
- Transformers: `4.57.1`
- Runtime: CPU, float32, no quantization, 2 CPU cores, approximately 13.6 GB
  reported system memory (12.6 GB available at preflight); CUDA unavailable.
- Image processor: minimum 50,176 pixels, maximum 1,048,576 pixels.
- Generation: deterministic (`do_sample=false`), maximum 48 new tokens.
- Persistence: append and fsync each raw response, with request fingerprints;
  resume is permitted only under the matching request and runtime contract.
- Session: `pidfactory-primary64-cpu`.
- Status: complete. All **64/64** responses were downloaded and matched against
  the private key; all have `status=ok`, with no missing or infrastructure
  failures. The Colab client disconnected after 63 responses, and the frozen
  runner resumed by validating request fingerprints and skipping completed
  requests before finishing the last one.
- Accuracy: 40/64 strict and semantic (62.5%). Exact response-schema
  compliance: 58/64 (90.6%); six integer outputs were verbose/truncated at the
  48-token cap. Capability results and limits are in
  `docs/evidence/final_evaluation_v1/qwen3vl2b_primary64_results.md`.
- Raw responses and runtime metadata were downloaded to
  `runs/final_evaluation_v1/qwen3vl2b_primary64_responses.jsonl` and
  `runs/final_evaluation_v1/qwen3vl2b_primary64_responses.metadata.json`.

The measured summed request latency was about 3.09 hours. The answer-free
inputs are frozen in
`docs/evidence/final_evaluation_v1/primary64_model_inputs.zip`; its allowlist
contains the 64 requests and images, with no private key or oracle records.

## Reproduction and scoring

The package was extracted and hash-verified in Colab using:

```bash
python scripts/colab_unpack_primary64.py \
  --archive /content/primary64_model_inputs.zip \
  --output /content/primary64
python scripts/run_primary64_qwen3vl_colab.py \
  --package /content/primary64 \
  --output /content/primary64_responses.jsonl \
  --max-new-tokens 48
```

The completed run's raw outputs were downloaded from
`/content/primary64_responses.jsonl` and
`/content/primary64_responses.metadata.json`. The command used to score locally
with the private owner key was:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/final_evaluation_v1/qwen3vl2b_primary64_responses.jsonl \
  --model-id Qwen/Qwen3-VL-2B-Instruct@89644892e4d85e24eaac8bacfd4f463576704203 \
  --out runs/final_evaluation_v1/qwen3vl2b_primary64_score
```

The scorer retains exact raw responses and separately reports strict and
semantic correctness, missing responses, infrastructure failures and
capability-level results. The synthetic 64/64 parser smoke fixture is only a
contract check and is not model evidence.

## InternVL3.5-8B primary run

This second configuration used the same frozen 64 requests and exact image
bytes on an authorized private Kaggle GPU kernel.

- Model: `OpenGVLab/InternVL3_5-8B-Instruct`
- Revision: `27506812aa9914804018996329e895977ee2d0c8`
- Kaggle CLI: 2.2.5, authenticated by the existing private Kaggle credentials
  file. The answer-free package was uploaded as private dataset
  `adityagayal/pidfactory-primary64-eval-v1`; the private kernel is
  `adityagayal/pidfactory-primary64-internvl35-v1`, version 2.
- Runtime: 2 Tesla T4 GPUs (15.6 GB each), PyTorch 2.11.0+cu130, CUDA 13.0,
  Transformers 4.57.1, Accelerate 1.15.0, float16, no quantization; pinned
  publisher remote code was enabled.
- Preprocessing: dynamic 448-pixel tiling, up to four grid tiles plus a
  thumbnail. Deterministic generation with 48 new tokens.
- Status: complete, 64/64 responses have `status=ok`, no missing or
  infrastructure failures; all response request fingerprints match the
  package.
- Score: 43/64 strict (67.2%), 47/64 semantic (73.4%), exact response format
  on 53/64 (82.8%). Mean latency 1,543 ms per request; summed latency 98.7
  seconds; kernel wall time including setup and model loading was about five
  minutes.
- Raw output, runtime metadata, and kernel logs are under
  `runs/kaggle_primary64_internvl_v1/output/`; the normalized score is under
  `runs/final_evaluation_v1/internvl35_primary64_score/`.
- The first kernel version failed before inference because Kaggle expanded the
  input ZIP and mounted its files directly. Version 2 detects and verifies the
  expanded answer-free package; the first run produced no model responses.

The combined paired analysis is in
`docs/evidence/final_evaluation_v1/multi_model_primary64_comparison.md`.
Results are not stable rankings: each capability has eight tasks, the source
set is development-derived, and the 16-item holdout has known typed-topology
overlap. Historical results from six configurations on a different 24-task
package remain separate.

## SmolVLM2 primary run

The first Colab attempt failed before inference because `num2words` was
installed into a different interpreter. A Kaggle-specific runner installed the
dependency in the active kernel interpreter and completed the frozen package.

- Model: `HuggingFaceTB/SmolVLM2-2.2B-Instruct`
- Revision: `be92141c8d0ceb98596a923c308ac2bbb4a7c466`
- Private Kaggle kernel: `adityagayal/pidfactory-primary64-smolvlm2-v1`, version 1.
- Runtime: two Tesla T4 devices (15.6 GB each), PyTorch 2.11.0+cu130,
  Transformers 4.57.1, Accelerate 1.15.0, float16, no quantization.
- Status: complete, all 64/64 responses successful; no missing or
  infrastructure-failure responses. All request and image hashes matched the
  frozen package.
- Score: 20/64 strict (31.25%), 27/64 semantic (42.19%). Mean request latency
  1,251.5 ms; summed request latency 80.1 seconds.
- Raw output and runtime metadata are under
  `runs/kaggle_primary64_smol_v1/output/pidfactory_primary64_smol2/`; normalized
  scoring records are under `runs/final_evaluation_v1/smol2_primary64_score/`.

The five-model comparison is in
`docs/evidence/final_evaluation_v1/multi_model_primary64_comparison.md`.

## Gemma 4 primary runs

Two Gemma 4 image models completed the same frozen 64-request package on
private Kaggle GPU kernels. Both used the same PNG bytes and answer-free input
records as the other primary models.

### Gemma 4 E2B-it

- Model `google/gemma-4-E2B-it`, Hugging Face revision
  `4adf15748de9e1a0097b6274cee9c15836c41c37` (Apache 2.0 model card).
- Kaggle source `google/gemma-4/transformers/gemma-4-e2b-it/1`, private kernel
  `adityagayal/pidfactory-gemma-4-e2b-primary64-v1`.
- Two Tesla T4 GPUs, PyTorch 2.11.0+cu130, Transformers 5.20.0,
  Accelerate 1.15.0, float16, no quantization; image token budget 560;
  deterministic generation with 48 new tokens.
- Status: 64/64 valid answers, no missing or infrastructure errors; strict and
  semantic accuracy 32/64 (50.0%). All 64 answers met the exact response
  format. Mean latency 1,249.8 ms; summed latency 80.0 s.
- Raw output and runtime metadata:
  `runs/kaggle_primary64_gemma4_v2/e2b-full-v1/output/`.
- Normalized scoring record:
  `runs/final_evaluation_v1/gemma4_e2b_primary64_scored/`.

### Gemma 4 E4B-it

- Model `google/gemma-4-E4B-it`, Hugging Face revision
  `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c` (Apache 2.0 model card).
- Kaggle source `google/gemma-4/transformers/gemma-4-e4b-it/1`, private kernel
  `adityagayal/pidfactory-gemma-4-e4b-primary64-v1`.
- Two Tesla T4 GPUs, PyTorch 2.11.0+cu130, Transformers 5.20.0,
  Accelerate 1.15.0, float16, no quantization; image token budget 560;
  deterministic generation with 48 new tokens.
- Status: 64/64 valid answers, no missing or infrastructure errors; strict and
  semantic accuracy 47/64 (73.4%). All 64 answers met the exact response
  format. Mean latency 1,570.6 ms; summed latency 100.5 s.
- Raw output and runtime metadata:
  `runs/kaggle_primary64_gemma4_v2/e4b-full-v1/output/`.
- Normalized scoring record:
  `runs/final_evaluation_v1/gemma4_e4b_primary64_scored/`.

The Gemma 4 parser preserves control tokens long enough to extract the final
user-facing answer and does not persist a thought channel. The actual runner is
`scripts/run_primary64_gemma4_kaggle.py`. Google documents the model classes,
image prompt construction, response markers and selectable image-token budget
in the [Gemma 4 model card](https://huggingface.co/google/gemma-4-12B-it) and
[Transformers guide](https://huggingface.co/docs/transformers/model_doc/gemma4).

### Gemma configurations that did not produce a valid evaluation

- Gemma 4 12B loaded from Kaggle model source version 2, but produced only
  padding tokens on all 64 requests. These are recorded as an adapter failure,
  not answers or a score. Kaggle source version 1 was not mounted. No 12B
  benchmark score is reported.
- Gemma 3 4B did not load: Kaggle returned HTTP 403 for the model files, so no
  requests were evaluated. No Gemma 3 score is reported.
- Earlier Gemma 4 attempts that returned empty strings or failed response
  parsing are preserved under `runs/kaggle_primary64_gemma4_v1/` and
  `runs/kaggle_primary64_gemma4_v2/`; they are excluded from the comparison.

Scoring reproduction for either completed Gemma run uses the same local command
shape as the other models; for example:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/kaggle_primary64_gemma4_v2/e4b-full-v1/output/pidfactory_primary64_gemma4_v2/gemma4_e4b/responses.jsonl \
  --model-id google/gemma-4-E4B-it@4ecc2ba63bcac23ba4a767fc87025b1450f84c9c \
  --out runs/final_evaluation_v1/gemma4_e4b_primary64_score
```

These results are descriptive on the same small, development-derived sample;
they do not establish a stable model ranking or generalization to unseen
topologies.

## Artifact/source validation note

The 96-task source dataset's saved-byte validation passes when its historical
render cross-check is disabled. Re-rendering those historical SVGs with the
current modified worktree does not reproduce their old PNG bytes for all
records (`render_cross_check_mismatch`); this is recorded as renderer-version
drift, not as validation of the new CAD redrafts. Each accepted CAD redraft has
its own saved-artifact validation report. Historical artifacts remain intact.

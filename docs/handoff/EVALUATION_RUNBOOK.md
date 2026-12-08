# Model evaluation and research runbook

Read [EVALUATION.md](../../EVALUATION.md), [local smoke](../LOCAL_VLM_EVALUATION.md), [comparison](../MODEL_COMPARISON_M19_2.md), [stability](../VULKAN_STABILITY_M19_2_1.md), and [M19.3 protocol](../VISUAL_REASONING_ANALYSIS.md). This guide is not a claim that any new experiment has run.

## 1. Choose the experiment before loading a model

Use mock for integration/scoring tests. For research choose a frozen development or independent holdout sample, task count, pair IDs, model/revision, input condition, prompt version, exact weights/projector, sampling, response schema, preprocessing, runtime build, device, memory guards, request/total budget, retry policy and output location. State what is being measured and what is not. Check `uv run pidfactory evaluate --help`. Cloud adapters accept any task count and evaluate declared pairs by default; explicit task/pair selectors or `--no-pairs` are optional. Both require `--allow-network` and `--allow-spend`; `--max-usd` provides an optional estimated cost cap. Gemini 2.5 Flash may have free-tier quota on eligible projects. No total timeout or output-token cap is set by default, while request timeouts still protect progress after a stalled call. See [CLOUD_VLM_SMOKE](../CLOUD_VLM_SMOKE.md). Do not send proprietary or real plant data.

## 2. Existing verified Windows model assets

| Model | Official HF repo and pinned revision | Quantization | Verified weight SHA-256 |
| --- | --- | --- | --- |
| Qwen3-VL-2B-Instruct | Qwen/Qwen3-VL-2B-Instruct-GGUF @ 52d6c8ffea26cc873ac5ad116f8631268d7eb503 | Q4_K_M | 089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae |
| Qwen3-VL-4B-Instruct | Qwen/Qwen3-VL-4B-Instruct-GGUF @ 1cd86afb9a95c410a6038ab3b40d8b578c892266 | Q4_K_M | 66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a |

Matching Q8_0 projector hashes:
- 2B: f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82
- 4B: 30ba2c7dd3127a4561b6cba9d13d0f711c91bdb38742e2f56d73c8cb596bd06d

Official links: [2B GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF), [4B GGUF](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF), [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases), [server docs](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md), [multimodal docs](https://github.com/ggml-org/llama.cpp/blob/master/tools/mtmd/README.md). Verify exact filenames, revision, published hashes, license and runtime compatibility before any new download; the recorded model license is Apache-2.0. Model and projector may not be interchangeable across sizes/revisions. Use existing assets; download only after disk/RAM/owner preflight. Model files and binaries do not go into Git. aria2c or a verified HF downloader may be used with resumable pinned URLs and hash verification; downloads are separate from offline inference. Never execute unreviewed remote model code.

Recorded runtime: llama.cpp 1.1.0-dev build 12845 commit b80ec40d0, driver 32.0.101.7088, Dell Inspiron 15 3520 i7-1255U/Iris Xe. Do not require other contributors to use identical hardware for development; exact comparison conditions must be labeled.

## 3. M19.3 execution — outstanding highest-priority research task

Source `runs/m14_main42` is ignored. Required source manifest SHA-256: e57f90f32cbab9c58d41c0a7d0fac3881ea4beb7116515a008ba7f4140d2c4dd. Frozen selection: [frozen_inputs.json](../evidence/m19_3/frozen_inputs.json), SHA-256 d99ffff3a69497c008cbaf3522ada7270ae80f575eaa84e6bea041c6724cd71f. Six mains plus layout variant `pair-layout-005`; do not select another set and call it the same experiment. The variant is requested by pair ID; include its base among main tasks. No M19.3 predictions exist at checkpoint.

Obtain original saved run from the owner and validate its actual bytes. The source manifest, PNG hashes and condition-specific input hashes in the freeze must match. A fresh generated run can have the same seed yet different template/code/rendering; use a new experiment ID if not identical. Validation of historical M14 may now flag the two known crossing wording issues in shortcut screening; preserve findings, distinguish them from saved-byte corruption, do not change the original artifact. If exact source unavailable, mark M19.3 blocked.

### Windows execution example (review paths, memory, permissions first)

Set PIDFACTORY_MODEL and PIDFACTORY_MMPROJ to the actual existing 4B files outside the repo; do not assume paths. Verify hashes, and read the frozen model/runtime fields. Do not pass --resume to a fresh directory. Check existing outputs first.

```powershell
$freeze = Get-Content docs/evidence/m19_3/frozen_inputs.json -Raw | ConvertFrom-Json
(Get-FileHash docs/evidence/m19_3/frozen_inputs.json -Algorithm SHA256).Hash
(Get-FileHash runs/m14_main42/manifest.json -Algorithm SHA256).Hash
(Get-FileHash $env:PIDFACTORY_MODEL -Algorithm SHA256).Hash
(Get-FileHash $env:PIDFACTORY_MMPROJ -Algorithm SHA256).Hash
uv run pidfactory validate --run runs/m14_main42
$common = @{
  Run = 'runs/m14_main42'
  ModelFile = $env:PIDFACTORY_MODEL
  Mmproj = $env:PIDFACTORY_MMPROJ
  TaskIds = @($freeze.main_task_ids)
  PairIds = @($freeze.pair_id)
  ModelName = 'Qwen3-VL-4B-Instruct'
  ModelRevision = '1cd86afb9a95c410a6038ab3b40d8b578c892266'
  ModelLicense = 'Apache-2.0'
  WeightQuantization = 'Q4_K_M'
  ProjectorQuantization = 'Q8_0'
  PromptVersion = 'm19_matched_v1'
  GpuDevice = 'Vulkan0'
  GpuLayers = 99
  ContextSize = 2048
  BatchSize = 512
  UbatchSize = 128
  MtmdBatchMaxTokens = 256
  ImageMinTokens = 1024
  FlashAttention = 'auto'
  MaxRequestsPerServer = 3
  DisableObsVulkanCapture = $true
  MinStartAvailableMemoryGiB = 6
  MinAvailableMemoryGiB = 1.5
  Temperature = 0
  SamplingSeed = 42
  MaxTokens = 96
  TotalTimeoutSeconds = 600
}
# Run sequentially, not concurrently; inspect first output and free RAM before second.
.\scripts\run_local_vlm_smoke.ps1 @common -InputCondition image_question -Output runs/m19_3_image_question
.\scripts\run_local_vlm_smoke.ps1 @common -InputCondition question_only -Output runs/m19_3_question_only
```

This is a proposed reproduction command derived from current CLI/runner signatures, not a run performed by the documentation author. Check the freeze model name and exact runtime metadata before executing; use the canonical frozen model identity if different. The 600-second total budget is proposed and may stop an incomplete run; report not-run records. If input hashes or guard fail, stop. For a partial existing run, add -Resume only with identical configuration; add -RetryErrors only for request errors, preserving snapshots. Do not overwrite a complete run or retry wrong/abstained answers to improve score. On Linux use a separately implemented and verified memory-safe runner or approved equivalent; don't bypass safeguards by invoking raw CLI on a memory-constrained system.

### Condition and request isolation

`image_question`: exact validated PNG + question + scalar response schema + settings, no graph or key.
`question_only`: identical question/schema/settings, no image field (not a blank image); same matched prompt version; abstain only if supplied evidence insufficient.
`graph_question`: separate exploratory diagnostic using neutral allowlisted graph structure; never send oracle program, answer, solution, metadata or precomputed answer-specific summary. Exclude it from image benchmark scores.
Each request independent; don't reuse prior chat context. Verify exact input hashes and no leakage. Source graph/key stays scorer-side. If changing model, prompt, quantization, image processing, device or backend, freeze a separate condition rather than resuming the old one.

## 4. Hardware safety and performance

Preferred 4B Windows baseline: Vulkan0, 99 layers requested, 37/37 offloaded observed, MTMD Vulkan backend, 2048 context, batch 512, ubatch 128, MTMD 256, image-min 1024, flash auto, one slot, three requests per server, OBS hook disabled child-only. Original images 1600×1000, observed 1550 image tokens. Require >=6 GiB available at start; stop below 1.5 GiB at runtime; no concurrent model loads. Respect actual host and budget. The prior 4B device-loss events remain unexplained; absence in six targeted requests isn't long-run proof. Do not change Windows TDR or globally disable layers. Use separate output and a small matched test for runtime changes; measure cold start and warm request separately.

Record requested vs actual device, offload fraction, buffer placement, vision backend log, activity, prompt eval (includes vision path), generation tokens/s, per-request end-to-end latency, initial/min available RAM, process working/private bytes, GPU shared/dedicated memory, per-engine counters, retries and failures. Never add shared GPU memory to RSS as guaranteed disjoint or report summed engines as normalized GPU percentage. Enumeration is not acceleration proof; model loading is not inference; request success is not correctness.

## 5. Model selection and alternate backends

Reuse the proven 2B/4B GGUF first. Other VLM candidates must accept real image inputs, fit RAM/context/disk, use compatible projector, have authorized license and a documented model card. A language-only LLM is suitable only for a clearly labeled text diagnostic. Test one real image before any sweep. Prefer same questions/bytes and equivalent instructions, record actual resizing and token counts; avoid resizing that destroys small tags. Don't infer performance from published general scores.

OpenVINO 2026.4.1/Python 3.13 device enumeration found Iris Xe only; no model inference verified. See [Optimum Intel](https://huggingface.co/docs/optimum-intel/openvino/models), [OpenVINO GenAI](https://github.com/openvinotoolkit/openvino.genai), [4B INT4 IR candidate](https://huggingface.co/OpenVINO/Qwen3-VL-4B-Instruct-int4-ov). GGUF is not OpenVINO IR. Use a separate uv environment and explicit device, inspect exact versions/license/disk/memory, verify actual vision and language execution. Different quantization/model conversion/preprocessing confounds backend-only comparison. SYCL, CUDA, ROCm, Metal are not current verified adapters; propose additive support. CPU comparison is possible as a separate condition, not yet measured. No additional backend required for closing M19.3.

## 6. Score and report

Persist completed predictions and explicit failures; retain first attempts and retries. Report N selected, issued requests, successful responses, correct, incorrect, abstain, invalid, request error, unscorable, not-run and exact denominators. Scored accuracy = correct/(correct+incorrect); attempted-accuracy field uses completed response denominator per current code, excluding transport errors; additionally report correct/all selected and first-attempt failure rate to avoid survivor bias. When denominator zero, use null/not applicable. Pair strict = both correct + expected equal/different relation; abstain is not correct consistency. Include coverage, per-family and per-answer-class results. Report image-minus-question-only comparisons per item; no causality or population-level accuracy from six tasks. Question-only correct may reflect textual leakage, domain knowledge, prior or chance. Fit any heuristic on separate development data; report majority/all-true baselines and held-out selection. Optional graph condition may help distinguish visual extraction from reasoning but is not definitive causal proof. Preserve raw evidence and publish only approved sanitized excerpts.

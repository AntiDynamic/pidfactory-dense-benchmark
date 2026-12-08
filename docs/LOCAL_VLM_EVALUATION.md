# Local VLM evaluation: first smoke run

The follow-up nine-question 2B versus 4B comparison, including per-question predictions, answer-key scoring, pair results, retries, hardware telemetry and artifact hashes, is documented in [M19.2 Local VLM Comparison](MODEL_COMPARISON_M19_2.md). Those results are a small development sample and do not represent a reliable model ranking. The 4B run experienced three Vulkan device-loss request failures on its first attempt; error-only resume preserved successful requests and recovered two main questions. A small batch and Vulkan-layer diagnostic was later recorded in [M19.2.1 Iris Xe Vulkan stability check](VULKAN_STABILITY_M19_2_1.md).

## Status and scope

This records one real, offline local inference run with Qwen3-VL-2B-Instruct. The run is a smoke test, not a reliable estimate of general model ability. Three frozen questions were sent once each, with no pair requests, prompt tuning, cloud inference, or API expenditure. The validated source run was `runs/m14_main42`; source manifest SHA-256: `e57f90f32cbab9c58d41c0a7d0fac3881ea4beb7116515a008ba7f4140d2c4dd`.

The inputs were frozen before inference in `runs/m19_local_smoke_v2/frozen_inputs.json`. It records each task ID, question, family, answer type, 1600×1000 image dimensions and image SHA-256. The model request itself contained only the validated PNG bytes, the question, a scalar JSON response schema and generation settings. Reference answers, graph data, oracle, pair membership and generator metadata were not sent.

## Hardware and inference configuration

| Item | Recorded value |
|---|---|
| Computer / OS | Dell Inspiron 15 3520 / Windows 11 |
| CPU | Intel Core i7-1255U |
| GPU | Intel Iris Xe Graphics; Vulkan device `Vulkan0` |
| Driver | 32.0.101.7088 |
| Physical RAM | 15.7 GB installed; minimum sampled available memory 3.77 GB |
| Runtime | llama.cpp `1.1.0-dev` build 12845, commit `b80ec40d0`, Clang 22.1.8 Windows x64 |
| Model | Qwen3-VL-2B-Instruct, Q4_K_M; repository revision `52d6c8ffea26cc873ac5ad116f8631268d7eb503`; Apache-2.0 |
| Model SHA-256 | `089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae` |
| Vision projector | `mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf`, Q8_0 |
| Projector SHA-256 | `f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82` |
| Runtime settings | Vulkan `-ngl 99`, projector device Vulkan0, context 2048, one server slot, image minimum tokens 1024, temperature 0, seed 42, max output 96 tokens, reasoning disabled |
| Network / cost | llama-server offline mode, bound to `127.0.0.1`; $0 API spend |

Model weights were kept outside the repository. The same llama-server process served all three questions. The input images were 1600×1000; llama.cpp's verbose multimodal trace reports a 50×31 image-token grid and a 1,550-token image batch for each image. The logs do not separately time image preprocessing/encoding from the rest of prompt evaluation.

## Predictions and scoring

Reference answers below were read from the validated task artifact only after model outputs were saved. They are included here for result interpretation and were not part of the model request.

| Family | Question | Reference | Prediction | State | Request latency | Prompt eval | Output / speed |
|---|---|---|---|---|---:|---:|---:|
| Tag | What tag is printed on the component directly upstream of pump P-8345 along the depicted process pipe? | `XV-8344` | `V-8343` | Incorrect | 40.156 s | 38.437 s / 1,635 tokens | 28 tokens / 17.17 tok/s |
| Path | Following the drawn design-direction arrows, does a process-piping route exist from IN-282 to OUT-284? | `true` | `ABSTAIN` | Abstain | 21.750 s | 20.383 s / 1,584 tokens | 22 tokens / 19.23 tok/s |
| Instrument | Which pressure transmitter is attached to vessel V-7070 by the dotted measurement line? | `PT-7074` | `PT-7074` | Correct | 24.744 s | 23.140 s / 1,576 tokens | 28 tokens / 19.82 tok/s |

The raw JSON outputs were respectively `{"answer":"V-8343","confidence":1.0}`, `{"answer":"ABSTAIN","confidence":null}`, and `{"answer":"PT-7074","confidence":1.0}`. The full responses, including timing fields, are retained in the local source run's `responses.jsonl`.

Counts: **3 attempted**, 1 correct, 1 incorrect, 1 abstention, 0 invalid responses, 0 request errors. Scored-only accuracy is 1/2 = **50%**; correct / all attempted is 1/3 = **33.3%**. Per-family scored accuracy: tag 0/1, instrument 1/1; path was abstained and therefore not scored. No paired evaluation was performed. These tiny denominators prohibit comparative or population-level conclusions.

The llama.cpp prompt-evaluation times include the image-token processing path and prompt processing; they are not isolated image-encoder timings. Completion generation rates were 17.17, 19.23 and 19.82 tokens/s. Wrapper request latencies include loopback request/response overhead. Sum of the three wrapper latencies was 86.650 s. The Windows monitor ran 33 samples spanning about 99.17 s, including server startup and shutdown.

## What GPU evidence establishes

The successful `llama-server.log` records:

- Vulkan device enumeration as Intel Iris Xe (`Vulkan0`).
- `offloaded 29/29 layers to GPU` and model tensors assigned to Vulkan0.
- A 224 MiB Vulkan KV buffer and 86.02 MiB Vulkan compute buffer for the text model.
- The multimodal runtime reporting `using Vulkan0 backend`, with a 355.55 MiB Vulkan compute buffer and an additional 24.93 MiB CPU compute buffer for MTMD.
- The Q8_0 vision projector loaded as part of the multimodal model.
- Windows GPU engine activity in 25 of 33 samples and peak shared GPU process memory of 2,862,026,752 bytes (about 2.67 GiB).

This establishes full model-layer offload and use of a Vulkan multimodal backend. The extra CPU compute buffer and CPU-side request/image preparation mean it does **not** establish that every operation, every vision sub-operation, or every inference step ran exclusively on the GPU. GPU engine activity was recorded as a sum across engine instances; its old maximum of 134.185 percentage points is not a normalized device utilization percentage. The original telemetry did not preserve each engine independently or sample CPU utilization, so those two measurements cannot be reconstructed for this run. It also does not show continuous 100% GPU load.

Peak llama-server working set was 3,669,819,392 bytes (about 3.42 GiB); peak private bytes were 3,909,248,000 bytes. These are separate Windows process counters and must not be added to shared GPU memory as though the allocations were guaranteed disjoint. Minimum sampled system-available memory was 3,774,500,864 bytes (about 3.52 GiB).

## First attempt and why it stopped

The earlier `runs/m19_local_smoke` attempt reached llama-server readiness, but the adapter's then-current startup guard inspected only a short log tail and did not find a model-layer offload line. It failed closed with `gpu_offload_unconfirmed` before issuing any inference request. That attempt produced no predictions and is not counted as an evaluation. The successful second attempt enabled verbose startup logging and set `--image-min-tokens 1024`; its complete log then contained the offload and backend evidence above. The first attempt was not repeated or reclassified as a successful run.

The successful run's original `metrics.json` still records zero confirmed offloaded layers because that file captured the earlier, incomplete startup-log parser state. The full `llama-server.log` is the primary backend evidence and contains the 29/29 and Vulkan multimodal lines quoted above. The adapter has since been tightened to parse the full startup log and fail closed if either model-layer or multimodal GPU evidence is missing; no inference was rerun for this correction.

## Reproduction

Install a compatible multimodal llama.cpp build, obtain the pinned model and projector outside the repository, then set their actual paths. The local launcher accepts explicit task IDs so the same frozen three-question selection can be replayed:

```powershell
uv run pidfactory evaluate --run runs/m14_main42 --provider local `
  --model Qwen/Qwen3-VL-2B-Instruct-GGUF `
  --model-revision 52d6c8ffea26cc873ac5ad116f8631268d7eb503 `
  --model-license Apache-2.0 `
  --weight-quantization Q4_K_M --projector-quantization Q8_0 `
  --model-file $env:PIDFACTORY_MODEL --mmproj $env:PIDFACTORY_MMPROJ `
  --llama-server llama-server --gpu-device Vulkan0 --gpu-layers 99 `
  --context-size 2048 --task-id t-d2b3a2986e5647e7 `
  --task-id t-f7b444ebf3868b6f --task-id t-7bb5542a763b0235 `
  --no-pairs --out runs/m19_local_replay
```

The committed smoke monitor script wraps this command and captures Windows GPU memory, engine counters, process memory and system available memory. Existing run artifacts, rather than a replay, were used for the measurements above. `scripts/run_local_vlm_smoke.ps1` now records individual engine counter paths and CPU utilization on future runs; those new fields do not retroactively repair the old sample file.

## Evidence provenance and limitations

Detailed local artifacts are under `runs/m19_local_smoke_v2/` (ignored from Git to avoid committing verbose machine logs). Important source hashes:

| File | SHA-256 |
|---|---|
| `runs/m14_main42/manifest.json` | `e57f90f32cbab9c58d41c0a7d0fac3881ea4beb7116515a008ba7f4140d2c4dd` |
| `runs/m19_local_smoke_v2/responses.jsonl` | `96bba2afacde2cf46b39c885d8a9e1f9c14e0522053fd6f5734588a6fb24df56` |
| `runs/m19_local_smoke_v2/frozen_inputs.json` | `c3dfa089979de6022b3505afb4d3c9f06016e63b8a136d307621eb1a87fc4bff` |
| `runs/m19_local_smoke_v2/llama-server.log` | `daed2963c4d7d79b0a1ad1b9ead878e9681aa2f47de0c70ea26ee771f82dfaa0` |
| `runs/m19_local_smoke_v2/resource_samples.csv` | `7488fb213bee1157332464f46f3c5a8f7de5d0574e6c092d9d33998d279db5de` |

The source run was generated on 2026-11-29. The test suite was not rerun for this documentation update. The focused local adapter suite and selective evaluation/report checks had previously passed before this evidence closure; updated scoring-denominator assertions receive a focused rerun as part of this change. Full release acceptance, M15 independent blind review, human/domain expert review, CPU-vs-GPU comparison and broad model evaluation remain open. No paid model calls were made.
## M19.2 comparison protocol and resumable runs

The working adapter is llama.cpp `llama-server`, bound to IPv4 loopback and launched in offline mode. `ModelProvider` defines the provider-neutral boundary. A local adapter must receive only the validated PNG bytes, question, typed response schema and generation settings; benchmark tasks, answers, graph data and oracle programs remain in the scoring process.

Before inference, freeze the selected task and pair-variant IDs and image SHA-256 values. M19.2 selection is recorded in `docs/evidence/m19_2/frozen_comparison.json`. Main and selected pair-variant responses are appended and flushed individually. Resume requires the frozen input manifest to match exactly, including model identity/revision, model and projector hashes, prompt and schema hashes, generation settings and selected pairs. A changed fingerprint is rejected. Requests not launched because the total time budget expired remain `not_run` and can be attempted by a compatible resume. Completed responses, including abstentions and request errors, are not silently repeated.

Example for an explicit model and frozen task selection:

```powershell
.\scripts\run_local_vlm_smoke.ps1 -Run runs/m14_main42 -Output runs/m19_compare/model -ModelFile $env:PIDFACTORY_MODEL -Mmproj $env:PIDFACTORY_MMPROJ -TaskIds t-... -ModelName Qwen/org-model -ModelRevision <hub-commit> -WeightQuantization Q4_K_M -ProjectorQuantization Q8_0 -PairIds pair-layout-002 -TotalTimeoutSeconds 1500
```

Do not treat the wrapper's successful process exit as evidence of correct answers. Inspect response records and scoring denominators. Local inference uses no paid API budget.


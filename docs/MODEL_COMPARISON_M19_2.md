# M19.2 Local VLM Comparison

## Status and scope

This is a small, frozen development comparison, not a model leaderboard or a population-level estimate. Both models received the same nine main questions, model-facing images, prompt, and generation settings. The two selected pair variants were evaluated separately. No reference answers, graph data, oracle programs, or pair labels were sent to either model. Inference was offline against llama.cpp bound to loopback; API spend was $0.

| Item | Value |
|---|---|
| Run date | 2026-11-30 (local machine date) |
| Inference implementation for initial 2B and 4B attempts | `241b01c` (`docs: freeze three-request GPU batch rotation`) |
| Error-only resume implementation | `6f6f834f9dcf926c84550872d3cf307934cfd3d9` (`feat: retry local inference errors on resume`) |
| Frozen source run | `runs/m14_main42` |
| Source manifest SHA-256 | `e57f90f32cbab9c58d41c0a7d0fac3881ea4beb7116515a008ba7f4140d2c4dd` |
| Frozen comparison file | `docs/evidence/m19_2/frozen_comparison_rotate3.json` |
| Frozen comparison SHA-256 | `185f83e7e7a99272d5872ade8494c091dfadf7b0c6abbf700e5107616885e7d5` |
| Condition | Vulkan, MTMD max batch tokens 256, new server after at most 3 requests |
| Generation settings | temperature 0, seed 42, context 2048, max output 96 tokens, image minimum tokens 1024 |
| Images | 1600 × 1000 source PNGs; llama.cpp logged a 50 × 31 (1,550-token) image grid |
| Runtime | llama.cpp `1.1.0-dev`, build 12845, commit `b80ec40d0`, Windows x86_64 |

The image grid and source image resolution were preserved across models. Prompt evaluation includes multimodal image processing; no separate vision-encoder timing was available.

## Model and hardware provenance

| | Qwen3-VL-2B-Instruct | Qwen3-VL-4B-Instruct |
|---|---|---|
| Repository | `Qwen/Qwen3-VL-2B-Instruct-GGUF` | `Qwen/Qwen3-VL-4B-Instruct-GGUF` |
| Revision | `52d6c8ffea26cc873ac5ad116f8631268d7eb503` | `1cd86afb9a95c410a6038ab3b40d8b578c892266` |
| Model quantization | Q4_K_M | Q4_K_M |
| Projector | Q8_0 | Q8_0 |
| Model SHA-256 | `089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae` | `66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a` |
| Projector SHA-256 | `f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82` | `30ba2c7dd3127a4561b6cba9d13d0f711c91bdb38742e2f56d73c8cb596bd06d` |
| Logged model-layer offload | 29/29 | 37/37 |

Hardware was a Dell Inspiron 15 3520, Intel Core i7-1255U, Intel Iris Xe integrated GPU, Windows 11, graphics driver 32.0.101.7088, and 15.7 GB installed RAM. Vulkan selected `Intel(R) Iris(R) Xe Graphics`. The logs confirm Vulkan multimodal backend use, model-layer offload and GPU compute activity. They do not prove that every vision operation or all inference work ran exclusively on the GPU. The integrated GPU shares system memory.

The 4B first attempt logged three `ErrorDeviceLost` events and HTTP 500 request errors. The run was resumed with `--retry-errors`, which retried only the three failed requests while retaining successful outputs. Two retried main questions then returned valid predictions; the topology-counterfactual variant returned an explicit abstention. No further device-lost message was logged during the retry. This recovery policy is part of the recorded condition, not evidence that the first attempt was error-free.

## Main-question results

`Correct`, `incorrect`, and `abstain` are scored states. `Latency` is wrapper request latency for the final recorded request attempt. For the three 4B requests that were retried, this is the retry latency and excludes the initial failed request. Prompt tokens and generated tokens are taken from llama.cpp request telemetry. Exact raw response JSON and all per-request fields are in each run's `responses.jsonl`.

| Family | Question | Reference | 2B prediction / state | 2B latency; output | 4B prediction / state | 4B latency; output |
|---|---|---:|---|---:|---|
| Branch | How many process-pipe branches leave junction J-6674 in the drawn direction? | `1` | `ABSTAIN` / abstain | 21.56 s; 23 tokens at 18.18 tok/s | `1` / correct | 31.56 s; 16 tokens at 5.62 tok/s |
| Bypass | Is there a depicted process-piping route from IN-4891 to OUT-4895 that does not pass through XV-4893? | `true` | `ABSTAIN` / abstain | 20.47 s; 22 tokens at 19.84 tok/s | `ABSTAIN` / abstain | 36.26 s; 18 tokens at 5.82 tok/s |
| Control | Which controller sends the blue dashed control signal to valve CV-RW498A? | `PIC-RWB676` | `PIC-RWB676` / correct | 21.28 s; 28 tokens at 20.74 tok/s | `PIC-RWB676` / correct | 39.70 s; 21 tokens at 5.87 tok/s |
| Count | How many vessels are drawn on this schematic? | `1` | `ABSTAIN` / abstain | 22.77 s; 23 tokens at 17.89 tok/s | `2` / incorrect | 36.66 s; 16 tokens at 6.45 tok/s |
| Crossing | Are the process lines joined at the filled-dot junction J-2488? | `true` | `ABSTAIN` / abstain | 23.73 s; 23 tokens at 17.54 tok/s | `true` / correct | 35.52 s; 15 tokens at 5.65 tok/s |
| Direct | Is V-413 directly joined to CV-RW2FC0 by a single drawn process pipe (with no component in between)? | `true` | `ABSTAIN` / abstain | 25.41 s; 23 tokens at 17.23 tok/s | `true` / correct | 38.43 s; 15 tokens at 6.65 tok/s |
| Instrument | Which pressure transmitter is attached to vessel V-2915 by the dotted measurement line? | `PT-RW55C0` | `PIC-RW9BE9` / incorrect | 25.67 s; 28 tokens at 18.12 tok/s | `ABSTAIN` / abstain | 38.92 s; 18 tokens at 6.61 tok/s |
| Path | Following the drawn design-direction arrows, does a process-piping route exist from IN-4859 to OUT-4864? | `true` | `ABSTAIN` / abstain | 24.57 s; 22 tokens at 17.57 tok/s | `ABSTAIN` / abstain | 38.78 s; 18 tokens at 6.92 tok/s |
| Tag | What tag is printed on the component directly upstream of pump P-1127 along the depicted process pipe? | `CV-RW15DC` | `V-1117` / incorrect | 25.79 s; 28 tokens at 18.36 tok/s | `CV-RW15DC` / correct | 35.43 s; 21 tokens at 5.78 tok/s |

The frozen task manifest contains the authoritative questions and image hashes; reference answers above were read from validated task artifacts after model outputs were saved. They were not included in inference requests.

## Scores and paired reasoning

| Measure | 2B | 4B |
|---|---:|---:|
| Main questions attempted | 9/9 | 9/9, including three request-error retries |
| Correct / incorrect / abstain / request error | 1 / 2 / 6 / 0 | 5 / 1 / 3 / 0 after retry |
| Scored-only accuracy | 1/3 = 33.3% | 5/6 = 83.3% |
| Correct per all attempted | 1/9 = 11.1% | 5/9 = 55.6% |
| Macro accuracy over families with at least one scored item | 33.3% | 83.3% |
| Mean wrapper latency, main questions | 23.47 s | 36.81 s |
| Mean prompt evaluation, main questions | 21.96 s | 33.79 s |
| Mean generated-token speed, main questions | 18.39 tok/s | 6.15 tok/s |

These accuracy values are descriptive for this frozen nine-question development sample only. The 4B scored-only denominator excludes three abstentions; the 2B denominator excludes six. The models were not compared on a large or independently held-out sample, so the apparent accuracy difference does not establish a general model ranking.

Two pairs were evaluated per model:

| Pair | Expected relation | 2B outputs | 4B outputs | Result |
|---|---|---|---|---|
| Layout-invariant (`pair-layout-002`) | Same answer, reference `1` | base abstained; mirror abstained | base `1`; mirror `2` | 2B unscorable; 4B relation failed and strict pair failed |
| Topology counterfactual (`pair-topology-001`) | Different answers, base `true`, variant `false` | base abstained; variant abstained | base abstained; variant abstained | Both models unscorable |

Pair scores: 2B had 0/2 scorable pairs. 4B had one scorable pair; relation accuracy was 0/1 and strict pair accuracy was 0/2. Abstentions are retained and are not treated as correct pair reasoning.

## Runtime, memory and GPU evidence

Telemetry uses Windows GPU counters. `peak_gpu_engine_cooked_value_sum` is a sum across engine instances and can exceed 100; it is not normalized device utilization. It must not be described as “GPU percent” or continuous saturation.

| Telemetry | 2B | 4B |
|---|---:|---:|
| GPU activity samples | 65/67 | 100/119 combined across initial run and retry (76/90 initial; 24/29 retry) |
| Peak shared GPU memory | 2.67 GiB | 4.21 GiB |
| Peak server working set | 3.49 GiB | 5.21 GiB |
| Peak server private bytes | 3.71 GiB | 5.44 GiB |
| Minimum sampled available system memory | 2.16 GiB | 0.43 GiB |
| Model layers offloaded in successful backend log | 29/29 | 37/37 |

Shared GPU memory and process working/private set are different counters and are not added together here. The 4B run approached memory pressure, so a repeated experiment should retain the three-request server rotation, batch limit, incremental persistence, and error-only resume. The telemetry counters establish observed activity but do not attribute every operation to the GPU. Prompt evaluation accounts for most measured latency; image encoding was not timed separately.

## Error and retry audit

The initial 4B attempt ended with request errors for crossing (`t-99a54bde30b3bdd1`), tag (`t-f16247512efc0895`), and the topology-counterfactual variant (`t-3348fb7ab51ef9a3-counterfactual`). The attempt snapshot is preserved at `runs/m19_2_4b_rotate3/attempts/20261130_012522/`. After the error-only resume, crossing produced `true` (correct), tag produced `CV-RW15DC` (correct), and the pair variant abstained. The consolidated final response files contain the latest result per item; the snapshot retains the original attempt-level record. The wrapper exit code was 0, while task outcomes are independently reported above. The original two runs used bounded-batch code at `241b01c`; retry execution used `6f6f834`.

## OpenVINO / Optimum Intel status

An OpenVINO 2026.4.1 runtime/device probe on Python 3.13 enumerated CPU and the Intel Iris Xe GPU. No OpenVINO model inference was performed in this comparison. Device enumeration alone is not acceleration evidence. llama.cpp Vulkan remains the only inference backend measured here. Qwen GGUF assets are not OpenVINO IR assets; backend comparison would require a separately converted/published OpenVINO model and would also change model packaging or quantization. See the official [Optimum Intel OpenVINO model documentation](https://huggingface.co/docs/optimum-intel/openvino/models), [export documentation](https://huggingface.co/docs/optimum-intel/openvino/export), and the [OpenVINO Qwen3-VL-4B INT4 model card](https://huggingface.co/OpenVINO/Qwen3-VL-4B-Instruct-int4-ov) for format and compatibility details.

## Reproduction and evidence files

The selected task IDs and pair membership are frozen in `docs/evidence/m19_2/frozen_comparison_rotate3.json`. Local evidence directories (model weights remain outside Git):

- 2B: `runs/m19_2_2b_rotate3/`
- 4B: `runs/m19_2_4b_rotate3/`
- First-attempt snapshot: `runs/m19_2_4b_rotate3/attempts/20261130_012522/`

The local run artifact hashes at report creation were:

| Artifact | SHA-256 |
|---|---|
| Frozen comparison | `185f83e7e7a99272d5872ade8494c091dfadf7b0c6abbf700e5107616885e7d5` |
| 2B main responses | `129f7ddb715d4f36d90df888a760acd03cadc2be04159a68e7307e05860f16c7` |
| 2B pair responses | `a0e75ea2589092d6d4c2ec48178c22aa23251c559cb2817217cd0196f58e91e8` |
| 2B server log | `b678312e82cb8d3813d5fbe3408fdbb5663619b1df192ac2e35a3865b5c07336` |
| 4B consolidated main responses, after retry | `0e9dea367d76d5b8aa55e121623aaa2d8efd4e92e4075c6a2dab8888e2a76475` |
| 4B consolidated pair responses, after retry | `39a9be016f9713bfc94237ee398d367bd015e862bba77775fc465294aff0b897` |
| 4B server log, including retry | `aadeceda89d5275f79ae22614aaaa9dc57e33e1d4e1c7474b5a7f7f5a22a5711` |

Each run retains `frozen_inputs.json`, `responses.jsonl`, `pair_responses.jsonl`, `pair_scores.jsonl`, `metrics.json`, `llama-server.log`, resource samples and summaries. The 4B wrapper was resumed with `--Resume -RetryErrors`; this re-used its frozen manifest and skipped successful requests. Both model runs used the same launcher and generation settings. Model files and binaries are machine-local and are not committed.

This report records a successful local model comparison with partial GPU device-loss recovery. It does not close the independent blind-review gate, full release acceptance, industrial realism review, or final benchmark release.

The follow-up targeted batch and Vulkan-layer diagnostic is documented in [M19.2.1 Iris Xe Vulkan stability check](VULKAN_STABILITY_M19_2_1.md). It completed a small number of 4B requests without device loss under both the OBS-disabled default-batch and balanced-batch conditions; it does not establish long-term stability.

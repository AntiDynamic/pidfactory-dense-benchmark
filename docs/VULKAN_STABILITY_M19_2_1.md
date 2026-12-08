# M19.2.1 Iris Xe Vulkan stability check

## Scope and limits

This is a small GPU-runtime diagnostic, not a model-accuracy benchmark or a long-run reliability claim. It reuses the frozen M14 images and Qwen3-VL-4B weights from M19.2. It tests the two main requests that had returned HTTP 500 after Vulkan device-loss logs and one topology-counterfactual pair. No full comparison or full pytest run was repeated. API spend was $0.

Date: 2026-11-30. Hardware: Dell Inspiron 15 3520, Intel Core i7-1255U, Iris Xe integrated GPU, 15.69 GiB installed RAM, graphics driver 32.0.101.7088. Inference runtime: llama.cpp `1.1.0-dev`, build 12845, commit `b80ec40d0`; Vulkan device `Vulkan0: Intel(R) Iris(R) Xe Graphics`. The model and projector were the same pinned Q4_K_M and Q8_0 files and SHA-256 hashes documented in [M19.2 Local VLM Comparison](MODEL_COMPARISON_M19_2.md).

## Vulkan layer investigation

`llama-server --list-devices` with `VK_LOADER_DEBUG=error,warn,layer` showed the OBS layer in the baseline instance call chain:

- `VK_LAYER_OBS_HOOK` was found through `C:\ProgramData\obs-studio-hook\obs-vulkan64.json` and loaded from `graphics-hook64.dll` as an implicit layer.
- The loader warned that this layer reports Vulkan API 1.3 while the application requested 1.4. This is an observed compatibility warning, not proof it caused device loss.
- Setting `DISABLE_VULKAN_OBS_CAPTURE=1` removed the OBS hook from the instance call chain while `Vulkan0` Iris Xe enumeration still succeeded. During both model runs, the llama-server log contains no OBS hook insertion and confirms GPU offload.
- A separate `VK_LOADER_LAYERS_DISABLE=~implicit~` list-device probe still showed the OBS layer inserted and no “forced disabled” warning. Therefore broad implicit-layer disable was **not verified as effective** for this invocation on this machine. It was not included in the inference conditions.

The OBS manifest documents `DISABLE_VULKAN_OBS_CAPTURE` as its layer-specific disable environment variable. Khronos documents `VK_LOADER_DEBUG` and `VK_LOADER_LAYERS_DISABLE=~implicit~` for loader diagnostics and disabling implicit layers. The observed behavior above takes precedence over assuming the broad variable worked. References: [OBS Vulkan layer manifest](https://github.com/obsproject/obs-studio/blob/master/plugins/win-capture/graphics-hook/obs-vulkan64.json), [Khronos loader debugging](https://github.com/KhronosGroup/Vulkan-Loader/blob/main/docs/LoaderDebugging.md), [Khronos loader interface and environment variables](https://github.com/KhronosGroup/Vulkan-Loader/blob/main/docs/LoaderInterfaceArchitecture.md).

## Installed llama.cpp options

The installed `llama-server --help` confirmed `--batch-size`, `--ubatch-size`, `--mtmd-batch-max-tokens`, `--ctx-size`, `--gpu-layers`, `--parallel`, `--device`, `--mmproj-device`, and `--flash-attn [on|off|auto]`. Existing logs report `flash_attn = auto` and contain `FLASH_ATTN_EXT` graph operations. The experiment records Flash Attention as `auto`; it does not claim a particular performance benefit from it. The server documentation is at [llama.cpp HTTP Server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Runtime conditions and outcomes

Both conditions held constant the model, projector, image dimensions, image token setting (1,550-token image grid), prompt, sampling, context (2048), GPU layer request (99), MTMD batch limit (256), one server slot, and three-request maximum per server. OBS capture was disabled in the llama-server child process, and loader diagnostics were enabled as `error,warn,layer`. Each run started with more than 7 GiB available memory. The wrapper recorded telemetry every second and would terminate the evaluation process tree if available RAM fell below 1.5 GiB. Neither safety stop triggered.

| Measure | OBS hook off; llama batch defaults | OBS hook off; balanced batches |
|---|---:|---:|
| Logical batch / physical microbatch | 2048 / 512 (installed defaults, now passed explicitly) | 512 / 128 |
| Main stress questions attempted | 2 | 2 same stress questions |
| Main stress predictions | crossing `true` correct; tag `CV-RW15DC` correct | crossing `true` correct; tag `CV-RW15DC` correct |
| Additional pair requests | none | bypass base and counterfactual variant; both abstained, pair unscorable |
| Wrapper exit code | 0 | 0 |
| Requests completed / request errors | 2 / 0 | 4 / 0 |
| Vulkan `ErrorDeviceLost` in run log | 0 | 0 |
| GPU model-layer offload | 37/37 | 37/37 |
| Multimodal Vulkan backend log | confirmed | confirmed |
| GPU activity samples | 16/22 | 32/39 |
| Peak shared GPU memory | 4.21 GiB | 4.03 GiB |
| Peak llama-server working set | 4.85 GiB | 4.97 GiB |
| Peak llama-server private bytes | 5.15 GiB | 5.21 GiB |
| Minimum sampled system-available memory | 2.10 GiB | 2.38 GiB |
| Available memory before model startup | 7.389 GiB | 7.454 GiB |
| Mean prompt-evaluation time for the same two main requests | 33.55 s | 30.76 s |
| Mean wrapper latency for those requests | 36.58 s | 33.24 s |
| Mean output generation rate for those requests | 6.42 tok/s | 7.94 tok/s |

The balanced condition used less peak shared GPU memory by about 0.18 GiB in these samples. It also had faster measured prompt evaluation and token generation for the two repeated images. With only two repeated questions per condition, these differences are preliminary and may reflect runtime variability. Both conditions completed without device loss, so this does not establish whether OBS capture or batch sizing caused the earlier failures. The 4B M19.2 comparison still logged three device-loss errors across its larger run and reached about 0.43 GiB minimum available RAM.

The Windows System log interval covering the previous M19.2 4B attempt and retry had no matching Display, Intel graphics, DxgKrnl, WHEA, GPU/TDR, or Vulkan events. The Application log had no matching `llama-server` Application Error or Windows Error Reporting event. A lack of event-log entries does not exclude a driver reset or GPU hang. Current plausible causes remain unconfirmed; the earlier run's memory pressure is a risk signal, not a proven cause.

GPU telemetry records Windows engine counter values and shared process memory. The aggregate engine cooked-value sum is not normalized device utilization and may exceed 100; it should not be reported as a GPU percentage. Process working set/private bytes are not added to shared GPU memory. Logs confirm full model-layer offload and observed GPU activity, not that every preprocessing or vision operation ran exclusively on the GPU.

## Code changes

- Added explicit `--batch-size` and `--ubatch-size` settings. Defaults are the installed build's previous implicit values (2048 and 512), preserving earlier run behavior; the settings are included in provider metadata and frozen-input resume identity.
- Added `--flash-attn auto|on|off`, defaulting to the prior `auto` behavior.
- Added optional child-process-only `--disable-obs-vulkan-capture`, `--disable-vulkan-implicit-layers`, and `--vulkan-loader-debug` settings. The three diagnostic variables are cleared from the child environment by default and added only when requested; the parent shell and Windows environment are not modified. Effective configuration is recorded in metadata and therefore changes resume compatibility.
- Added `-MinStartAvailableMemoryGiB` (default 6.0) and `-MinAvailableMemoryGiB` (default 1.5) to the PowerShell run wrapper. It refuses startup below the requested initial headroom, samples available memory while running, and kills the evaluation process tree if the runtime floor is crossed. Completed JSONL records remain incrementally persisted.

## Focused checks

- `uv run ruff check src/pidfactory/local_vlm.py src/pidfactory/cli.py tests/unit/test_local_vlm.py` — passed.
- `uv run ruff format --check src/pidfactory/local_vlm.py src/pidfactory/cli.py tests/unit/test_local_vlm.py` — passed.
- `uv run mypy src/pidfactory/local_vlm.py src/pidfactory/cli.py` — passed.
- `uv run pytest -q tests/unit/test_local_vlm.py --durations=5` — 16 passed in 1.99 s.
- PowerShell parser check for `scripts/run_local_vlm_smoke.ps1` — passed.
- `uv run pidfactory evaluate --help` — confirms the new batch, Flash Attention, and Vulkan diagnostic options.
- No full pytest suite, large dataset generation, or paid API request was run.

Two balanced-condition invocations stopped before model startup and had zero GPU samples: one referenced a misspelled projector filename (wrapper exit 1); the next omitted the topology pair's base task and was rejected by the CLI (evaluation exit 4, wrapper exit 1). The corrected invocation used a fresh output directory, included the pair base, and completed successfully. These failed preflights are retained at `runs/m19_2_1_balanced/` and `runs/m19_2_1_balanced_retry/`.

## Reproduction artifacts and recommendation

- OBS-only/default batches: `runs/m19_2_1_obs_only/`
- OBS-only/balanced batches and topology pair: `runs/m19_2_1_balanced_final/`
- Vulkan device and layer discovery traces: `runs/m19_2_1_vulkan_diagnostics/`
- Source tasks and images: `runs/m14_main42/`

SHA-256 hashes bind the principal saved run evidence:

| Artifact | SHA-256 |
|---|---|
| OBS-only frozen inputs | `149d34fc79edd1f0e5f3c92aa0cdf83a39e72c156fdf89f8ec028def6f81b72b` |
| OBS-only responses | `d1a0900429080a52b89c45b2da04d146863641916cdd035191a42f58bd972128` |
| OBS-only server log | `858819a7ab423d1807c8c41e4bef0a06147105252c8151eaee51e65f0373f519` |
| OBS-only resource samples | `d099b59678c12f87a41897d5274032387e3a07c2bbece7cba2d94c0d360d2571` |
| Balanced frozen inputs | `3772bbe14f0a2f6363fe92a4e40e9da92d15b3539f32005c040ff9886b996975` |
| Balanced responses | `28a40f24abfa7eb96429dc151731af495d5ecceab3dafbd0972917f0a292ec9f` |
| Balanced pair responses | `f073c20348755fccc2ae28a53065505e0abd528264df03faffc21d3567d49c33` |
| Balanced server log | `df35082fb7e1f220f73362e2bfb873e5d02c76e51e8626f520808b9a1f530430` |
| Balanced resource samples | `328dbff83709afeb3b93208d70b01f9f5304e2ecfd4a4f207721786d2d223788` |

Recommended next 4B development setting: Vulkan Iris Xe, OBS capture disabled for the llama-server child, batch 512, microbatch 128, MTMD batch 256, context 2048, image minimum tokens 1024, Flash Attention `auto`, one slot, and a three-request server rotation. Require at least 6 GiB available before startup and stop below 1.5 GiB during a run. Treat this as a cautious tested setting, not a production reliability guarantee. Do not disable all implicit layers by default: the current probe did not verify that this setting removes the OBS hook, and disabling unrelated layers would alter the environment more broadly than needed.

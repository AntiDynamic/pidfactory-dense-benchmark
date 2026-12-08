# User guide

[Documentation](README.md) · [Generation](GENERATION.md)

## Installation

Run from a checkout of PIDFactory. Python 3.13 and uv are the shared baseline; see the [platform guide](handoff/PLATFORMS.md) for native Cairo and platform-specific setup.

```sh
uv python install 3.13
uv sync --locked --dev
uv run pidfactory doctor
uv run pidfactory --help
```

The doctor command checks the local environment, including a PNG rendering smoke test. It does not require an API key.

## Generate and inspect

```sh
uv run pidfactory demo --offline --seed 42 --out runs/demo
uv run pidfactory generate --config examples/config.yaml --seed 42 --count 30 --out runs/sample
uv run pidfactory validate --run runs/sample
uv run pidfactory analyze-diversity --run runs/sample
uv run pidfactory screen-shortcuts --run runs/sample
uv run pidfactory report --run runs/sample
```

Use new output directories for new experiments. Generation uses a finite attempt budget. A nonzero exit code indicates failure; inspect the structured diagnostic rather than treating an incomplete run as successful.

The run contains SVG and PNG diagrams, semantic graphs, task JSONL, validation records and a manifest. Open `runs/sample/report/index.html` after reporting. See [tasks and data](../TASKS_AND_DATA.md) for the artifact contract.

## Inspection and review

Use `uv run pidfactory inspect --help` to locate a task and its oracle information. The `review-pack` command produces an answer-bearing inspection bundle; `blind-review-export` creates neutral reviewer inputs with a separate owner mapping. Keep the inspection bundle and owner mapping away from blinded reviewers and model providers.

## Mock evaluation

```sh
uv run pidfactory evaluate --run runs/sample --provider mock --out runs/sample/evaluations/mock
uv run pidfactory report --run runs/sample
```

The mock adapter intentionally produces varied response states to exercise scoring. Its results are not model performance measurements.

## Local model evaluation

Install a compatible multimodal llama.cpp build and obtain the model and vision projector separately. Store both outside tracked source. Supply the exact model revision, license and quantization labels.

Example for a PowerShell environment with a compatible Qwen3-VL model and Vulkan device:

```powershell
uv run pidfactory evaluate --run runs/sample --provider local `
  --model Qwen/Qwen3-VL-2B-Instruct-GGUF `
  --model-revision 52d6c8ffea26cc873ac5ad116f8631268d7eb503 `
  --model-license Apache-2.0 `
  --weight-quantization Q4_K_M --projector-quantization Q8_0 `
  --model-file $env:PIDFACTORY_MODEL --mmproj $env:PIDFACTORY_MMPROJ `
  --llama-server llama-server --gpu-device Vulkan0 --gpu-layers 99 `
  --context-size 2048 --total-timeout-seconds 600 `
  --out runs/sample/evaluations/local
```

Adjust model identity and hardware settings to the actual installed assets. Use `--task-id` or `--pair-id` for bounded subsets, `--no-pairs` to exclude pairs, and `--input-condition` to select a diagnostic condition. Resume with identical inputs using `--resume`; add `--retry-errors` to retry request errors. The local adapter communicates with a loopback llama-server.

The standard CLI also has bounded OpenAI and Gemini image-question smoke adapters. See [CLOUD_VLM_SMOKE](CLOUD_VLM_SMOKE.md) for model IDs, `.env` setup, explicit network/spend flags, task-count restrictions and privacy notes. Never send owner-side answers or provenance to a real model. Frozen external research runs have their own request packages, scripts and scoring instructions.

See the [evaluation protocol](../EVALUATION.md), [runbook](handoff/EVALUATION_RUNBOOK.md) and [CLI reference](../CLI_AND_ACCEPTANCE.md).

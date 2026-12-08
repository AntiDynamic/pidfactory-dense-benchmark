# InternVL3.5-8B exploratory development run

This evidence combines a completed 72-request Kaggle run and a 3-request Colab T4 smoke run for the same frozen answer-key-free package. The private owner key is not included.

## Full Kaggle run

The completed run used `OpenGVLab/InternVL3_5-8B-Instruct` at revision `27506812aa9914804018996329e895977ee2d0c8`, FP16 without quantization, Transformers 4.57.1, and two Tesla T4 GPUs. It produced 24 parsed records in each of image+question, question-only, and textual-graph conditions.

Strict scoring against the owner key gives 12/24 (50%) in each condition, 0/4 complete families, 0/14 pivotal comparisons in image condition, and 1/14 in graph condition. All 72 records have status `ok`; these are exploratory results over four underlying graph families, not broad benchmark claims. See `kaggle_full/score_strict.json` for the complete metrics and `kaggle_full/*.jsonl` for raw responses.

## Colab smoke

The CLI provisioned one Tesla T4 with 14.56 GiB VRAM. InternVL loaded in FP16 with `device_map=auto`; layers 28–35 and several output modules were offloaded to CPU. One request per condition completed with parsed responses. On this tiny smoke subset, 2/3 responses matched the owner key (image 1/1, question-only 0/1, graph 1/1). The image processor used three 448×448 tiles.

The three Colab request IDs match the first request in each corresponding full Kaggle condition, and the raw responses were identical across those matched requests. This is an environment consistency check on three examples, not an independent reliability estimate. The Colab runtime was stopped after the smoke.

## Reproduction and integrity

The original request bundle SHA-256 is recorded in `manifest.json`. Per-file hashes are listed there. The bundle contains only model-facing requests and inference code; no answer key, owner key, or reviewer mapping was uploaded.

# Qwen3-VL-8B full development run

The private Kaggle kernel completed 72 independent requests: 24 each for image plus question, question only, and textual graph plus question. It ran on two Tesla T4 GPUs with Transformers 4.57.1 and PyTorch 2.11.0+cu130. The model used `device_map="auto"`; the two devices were sharded, not treated as one pooled GPU.

- Model: `Qwen/Qwen3-VL-8B-Instruct`
- Revision: `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`
- Precision: float16
- Quantization: none
- Image source: 1,800 × 1,100 pixels
- Frozen processor budget: 1,048,576 pixels; the image condition was processed as 1,280 × 800 (4,000 patch rows / about 1,000 visual tokens)

## Results

| Condition | Strict and semantic accuracy | Response vector | Complete families | Pivotal comparisons |
|---|---:|---|---:|---:|
| Image + question | 12/24 (50.0%) | 24 YES, 0 NO | 0/4 | 0/14 |
| Question only | 12/24 (50.0%) | 0 YES, 24 NO | 0/4 | 0/14 |
| Textual graph + question | 12/24 (50.0%) | 24 YES, 0 NO | 0/4 | 0/14 |

All 72 responses satisfied the frozen JSON Boolean schema. The response vectors differ by evidence condition despite equal item accuracy. That is a useful observed protocol pattern, but the four families are clustered and do not support broad model conclusions. Every condition had zero fully correct answer-changing pivotal pairs. Independent human review remains pending.

The raw request records, output metadata, model device map, runtime, latency, peak memory, and logs are preserved here. The owner key was not uploaded to Kaggle; the strict and semantic score files were produced locally from the separate key.

Reproduce scoring locally:

```bash
uv run python scripts/score_multimodel_family_run.py \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --run-root docs/evidence/multimodel_smoke_attempt_6 \
  --label qwen8_full_v6 \
  --normalization strict \
  --out /tmp/pidfactory-qwen8-strict.json
```

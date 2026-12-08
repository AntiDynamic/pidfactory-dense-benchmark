# Multi-architecture GPU run 5

This completed private Kaggle run used two Tesla T4 devices. The two GPUs were used through the model's recorded `device_map="auto"`; their memory is not represented as one pooled GPU. Runtime versions, per-device memory, exact model revisions, device maps, processor details, request hashes, raw outputs and failures are preserved alongside this report.

## Full Phi-3.5 Vision development run

`microsoft/Phi-3.5-vision-instruct`, revision `12b77fb40b63a2c73c68243d3f767aab688a1b2a`, completed all 72 requests: 24 each for image plus question, question only, and textual graph plus question. All 72 responses parsed under the frozen Boolean JSON contract. Image requests used the Phi HD cropper and produced two 336 × 336 crops. The owner key was used locally to score the responses and was not uploaded to the model runtime.

| Condition | Strict accuracy | Correct | Response counts | Complete families | Pivotal comparisons |
|---|---:|---:|---|---:|---:|
| Image + question | 58.3% | 14/24 | 4 true, 20 false | 0/4 | 0/14 |
| Question only | 50.0% | 12/24 | 0 true, 24 false | 0/4 | 0/14 |
| Textual graph + question | 50.0% | 12/24 | 0 true, 24 false | 0/4 | 0/14 |

Across the 18 answer-preserving matched contexts per condition, the image condition had 11/18 both-answer-correct and 18/18 raw-consistent pairs; question-only and graph each had 9/18 both-answer-correct and 18/18 raw-consistent pairs. These are response patterns on four related graph families, not independent samples. The results are exploratory and do not establish the model's internal reasoning.

The image condition is two correct items above the all-false baseline on this 24-item set; question-only and graph match that baseline. That small image-condition difference is not a stable estimate of visual benefit. Every condition still had zero fully correct families and zero fully correct pivotal pairs.

Two representative image-condition errors, one false negative and one false positive, are available in [`failure_examples/index.html`](failure_examples/index.html). The author visually inspected these native-resolution images. Their visible direction cues make the errors consistent with a direction-related failure pattern, but this is not independent visual reconstruction and does not establish the model's internal reasoning.

## Qwen3-VL-8B-Instruct smoke only

`Qwen/Qwen3-VL-8B-Instruct`, revision `0c351dd01ed87e9c1b53cbc748cba10e6187ff3b`, loaded successfully on the same worker and completed one request per evidence condition. This verifies model loading and request handling only. These three smoke requests are not scored as a benchmark sample and do not support accuracy claims. The run recorded a 1,280 × 800 processed image from the 1,800 × 1,100 source for the image condition, using about 1,024,000 image pixels; peak allocated GPU memory for the one image request was about 8.42 GB.

## Reproduction and scoring

Raw model output is stored in the per-condition JSONL files. The strict score and supplementary semantic-normalized score are separate files; here they agree because every Phi response was valid JSON. The score summaries intentionally contain no family mapping or private owner key.

```bash
mkdir -p /tmp/pidfactory-smoke-v5-score/phi35
cp -a docs/evidence/multimodel_smoke_attempt_5/phi35/smoke_v5_qwen8_phi_full \
  /tmp/pidfactory-smoke-v5-score/phi35/
uv run python scripts/score_multimodel_family_run.py \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --run-root /tmp/pidfactory-smoke-v5-score \
  --label smoke_v5_qwen8_phi_full \
  --normalization strict \
  --out /tmp/pidfactory-smoke-v5-strict.json
```

The 8B smoke folder contains one response per condition and should not be interpreted as a complete run. Independent human review remains pending.

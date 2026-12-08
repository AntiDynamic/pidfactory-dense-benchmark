# Qwen3-VL development evaluation v2

This is an exploratory development evaluation over four graph-certified
intervention families. Blind human review is pending; these results are not a
final benchmark claim.

## Full Colab run

The run contains 144 actual requests: 24 per condition for each model. Both
models ran on a Tesla T4 with float16 weights, no quantization, SDPA attention,
Transformers 4.57.1, PyTorch 2.14.1+cu130, and a 1,048,576-pixel processor
ceiling. Native images were 1800 × 1100 and processed to 1280 × 800.

| Model | Graph strict | Image strict | Question-only strict | Complete families |
|---|---:|---:|---:|---:|
| Qwen3-VL-2B-Instruct | 50% | 0% | 0% | 0 of 4 in every condition |
| Qwen3-VL-4B-Instruct | 50% | 50% | 0% | 0 of 4 in every condition |

The 2B model produced invalid responses for all image and question-only tasks.
The 4B model abstained on every question-only task. Semantic-normalized scores
are in `results.json`; they are reported separately and do not replace strict
assigned-task scores. These outputs do not isolate a visual-extraction cause:
both models were at 50% on the graph condition as well as the image condition.

Pinned model revisions, raw response records, request-order hashes, latency,
memory use, and aggregate scores are preserved in this directory. Raw responses
are provided so each question can be inspected. The private owner key is excluded.
The [failure atlas](failure_atlas.html) aligns each native image, question,
reference answer, raw response and status across all six model-condition pairs.

## Kaggle smoke

The corrected private Kaggle kernel completed six genuine requests, one for each
model-condition pair, on two Tesla T4 devices. It used Transformers 5.20.2 and
the same pinned model revisions. This environment is recorded separately from
the full Colab run. On these six smoke requests, 2B returned string-valued
Booleans that failed the strict schema in all three conditions; 4B abstained on
the question-only request, returned a valid Boolean for graph input, and returned
a string-valued Boolean for the image input. The scorer accepted all six records
and retained their raw statuses.

## Reproduction

Rebuild this package from the local raw Colab outputs and private owner key:

```bash
uv run python scripts/curate_qwen3vl_development_run.py \
  --run-root runs/pidfactory_colab_full_v2 \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --out docs/evidence/qwen3vl_development_v2 \
  --kaggle-smoke-root /path/to/pidfactory_eval
```

The last argument is optional. It expects the downloaded Kaggle smoke output
directory containing `smoke_summary.json`, `kaggle_runtime.json`, and the two
model output directories.

## Interpretation limits

- The study contains four related intervention families, not 24 independent
  graph structures.
- No causal conclusion about visual extraction or internal reasoning follows
  from final responses alone.
- The 2B strict failures are partly response-format failures; semantic
  normalization is supplemental behavior analysis only.
- Human review remains pending, and no holdout set was evaluated here.

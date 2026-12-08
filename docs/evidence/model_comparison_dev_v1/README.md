# Exploratory model comparison

This chart combines the preserved Qwen3-VL-2B/4B development evaluation with a full 72-request SmolVLM2 2.2B run on the same 24-item package (four graph families). Exact model revisions and score inputs are recorded in `chart_data.json`.

- **Strict** means the original Boolean JSON response contract.
- **Semantic** means the preserved semantic-normalized scores for the Qwen run, and the separate exact `relaxed_v1` parser for SmolVLM2.

The strict/semantic gap is response-format sensitivity, not additional task evidence. The image, question-only, and graph conditions remain matched per configuration. Every condition has 24 assigned questions, but these are clustered in four related families. Independent human review is pending; these values are exploratory and should not be treated as final benchmark estimates.

Rebuild with:

```bash
uv sync --extra analysis
uv run python scripts/plot_multimodel_development_comparison.py
```

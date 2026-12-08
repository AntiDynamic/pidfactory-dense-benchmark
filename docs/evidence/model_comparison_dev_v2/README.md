# Exploratory model comparison, four configurations

This figure combines the preserved Qwen3-VL-2B/4B and SmolVLM2 2.2B runs with the completed 72-request Phi-3.5 Vision run. Every condition has the same 24 assigned questions from four related graph families. Qwen3-VL-8B is omitted because only one smoke request per condition has completed.

- **Strict** uses the frozen Boolean JSON response contract.
- **Semantic** uses the preserved semantic-normalized scores; for Phi-3.5 all responses were valid under the strict contract, so both values match.
- The SmolVLM2 semantic score is a separate exact `relaxed_v1` normalization and does not replace its strict score.

Phi-3.5 scored 14/24 on image plus question and 12/24 in each no-image condition. It returned 20 `false` and 4 `true` image answers, and 24 `false` answers in both question-only and graph conditions. It had 0/4 complete families and 0/14 fully correct pivotal comparisons in every condition. The two-item image-condition difference from the all-false baseline is exploratory only; these are four clustered families, and independent human review is pending.

The figure describes observed responses, not internal model reasoning or broad capability rankings. Strict and semantic scores can differ because of output formatting.

Rebuild with:

```bash
uv sync --extra analysis
uv run python scripts/plot_multimodel_development_comparison.py
```

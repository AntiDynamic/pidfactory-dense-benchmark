# Exploratory model comparison, five configurations

This figure combines the preserved full 24-item development runs for Qwen3-VL-2B, Qwen3-VL-4B, Qwen3-VL-8B, SmolVLM2 2.2B, and Phi-3.5 Vision. Every model has 24 assigned requests in each of the image plus question, question-only, and textual-graph conditions, drawn from the same four related intervention families.

- **Strict** uses the frozen Boolean JSON contract.
- **Semantic** uses the preserved semantic-normalized scores. Qwen3-VL-8B and Phi-3.5 responses were valid under the strict contract, so their strict and semantic scores match.
- The SmolVLM2 semantic score uses the separately versioned exact `relaxed_v1` normalization and does not replace its strict result.

Qwen3-VL-8B scored 12/24 in all three conditions. Its observed response vectors were all `YES` with image or textual graph evidence and all `NO` for question-only. Phi-3.5 Vision scored 14/24 on image questions and 12/24 in both no-image conditions. All five models had zero complete intervention-family successes in the cited runs. The model results and conditions are exploratory; independent human review is pending, and each model's 24 tasks come from only four graph families.

The figure compares observable responses, not internal reasoning or broad model capability. Differences in strict and semantic bars reflect response-contract failures where present.

Rebuild with:

```bash
uv sync --extra analysis
uv run python scripts/plot_multimodel_development_comparison.py
```

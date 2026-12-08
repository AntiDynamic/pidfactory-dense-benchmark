# Research v4 common development benchmark

A balanced development dataset generated with the current diagnostic grammar. It passed the saved-byte validator and the current deterministic shortcut screen. This is a reproducible development benchmark, not the completed scientific benchmark or a model-evaluation result.

## Coverage and construction

- Generator source commit: `e9c6c8f7616a4e9d6d5a4243b9d0a3613acf9a20`
- Shortcut-screen source commit: `17b32813c1ddd90bac6e0bf34a41d40154ad7738`
- Seed: `20261204`
- Accepted question tasks: 96 in 244 attempts; 148 candidates rejected
- Question operations: 9 families, 10–11 accepted tasks per family
- Graph instances: 96 distinct semantic graph hashes
- Typed topology classes: 45
- Layout-invariant variants: 5 additional images, grouped with their source graphs
- Saved-byte validation: passed for 96 tasks and 5 pair variants
- Shortcut screen: no current deterministic-screen flags
- Saved artifact SHA-256 inventory: `SHA256SUMS` (411 files)

The nine question families are count, tag, direct connection, path, bypass, branch, instrument, control and crossing. The dataset does not contain certified evidence-sufficiency tasks or answer-changing counterfactual families. The five pairs are layout-invariant, answer-preserving variants.

## Shortcut measurements and limits

The screen reports no flags. Its per-family majority baselines range from 10% to 75%; the highest is count at 9/12, on a small sample. Exact question text repeats in 7 groups covering 19/101 task records. The repeated-string lookup gets 17/19 (89.5%) by resubstitution, but only 2 groups contain different answers. This is not a held-out classifier or a model result. The screen does not establish that every item requires image evidence and does not cover all possible visual or linguistic shortcuts.

`graph_family_split.json` assigns all records sharing a semantic graph hash to the same split. It places 18/96 graph groups in holdout (19 task records including paired layouts) and 78/96 in development (82 task records). Typed topology classes can overlap across splits, as recorded in the split file.

## Status

No model was evaluated on this package. A blinded 101-item answer-first review package is prepared at `docs/evidence/human_review_common_development_v1/`; independent reviewer responses have not been collected. The set is suitable for preparing a common development inference workload after request packaging; do not claim that it establishes model capabilities or constitutes a final holdout benchmark. Historical evaluations remain separate.

## Reproduction

```bash
uv run pidfactory generate \
  --config docs/evidence/research_v4_common_development_20261203/generation_config.json \
  --out runs/research_v4_common_candidate_replay_20261203
uv run pidfactory validate --run runs/research_v4_common_candidate_replay_20261203
uv run pidfactory screen-shortcuts --run runs/research_v4_common_candidate_replay_20261203
uv run pidfactory analyze-diversity --run runs/research_v4_common_candidate_replay_20261203
```

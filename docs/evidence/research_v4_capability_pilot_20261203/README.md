# Research v4 capability pilot

This is a current-code development pilot, not the frozen final benchmark.

- Generator source commit: `4067931af3e173237cd9b703d57c21d22c8a9a4f`
- Seed: `20261203`
- Accepted tasks: 12 from 20 attempts
- Operations: constrained reachability, crossing/junction discrimination, instrument tracing, and multi-hop path reasoning (3 tasks each)
- Typed topology classes: 10 across 12 graph instances
- Layout-invariant pairs: 5
- Saved-artifact validation: passed for 12 tasks and 5 pair variants
- Shortcut screen: no flags; 17 records including pair variants, 12 exact question strings, 5 repeated-question groups, 0 groups with different answers
- Model inference and human review: not run

The exact-question lookup accuracy is 1.0 on the repeated groups only, with 58.8% coverage. All repeated groups are answer-preserving layout pairs, so this measures repeat consistency and does not test answer-changing counterfactual sensitivity. The singleton tasks are not scored by that lookup baseline. The task-level per-operation majority baselines range from 50% to 75% on very small samples and are descriptive only.

This pilot does not cover certified evidence sufficiency, does not contain answer-changing matched families, and is not a broad model evaluation set. Do not interpret it as the planned 96-question benchmark.

Reproduce generation and checks:

```bash
uv run pidfactory generate --config docs/evidence/research_v4_capability_pilot_20261203/generation_config.json --out runs/research_v4_capability_pilot_20261203
uv run pidfactory validate --run runs/research_v4_capability_pilot_20261203
uv run pidfactory screen-shortcuts --run runs/research_v4_capability_pilot_20261203
uv run pidfactory analyze-diversity --run runs/research_v4_capability_pilot_20261203
```

The exact generation configuration is included as `generation_config.json`.

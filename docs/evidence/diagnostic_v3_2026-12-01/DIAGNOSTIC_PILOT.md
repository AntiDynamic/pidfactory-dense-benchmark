# diagnostic_v3 development pilot

> **Correction (2026-12-01):** The initial visual note below incorrectly reported an
> overlap in `multi_stage-5487-rw24a25cfb.png`. Reinspection of the native image and
> its saved visual-quality report found no label-collision violation. See
> [P0_FOLLOWUP_AUDIT.md](P0_FOLLOWUP_AUDIT.md). The immutable run is retained; this
> report corrects the interpretation, not the artifacts.

Date: 2026-12-01
Branch/base: `feature/m18-compositional-grammar` / `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5`
Run directory: `runs/diagnostic_pilot_balanced_20261201/` (local ignored run output; not historical evidence)

## Commands and outcome

- `uv sync --locked --dev` — completed.
- `uv run ruff check src tests` — passed.
- `uv run ruff format --check src tests` — passed.
- `uv run mypy src` — passed (41 source files).
- `uv run pytest -m 'not slow'` — **176 passed, 21 deselected**, 338.90s.
- `uv run pidfactory generate --config examples/diagnostic_v3.yaml --out runs/diagnostic_pilot_balanced_20261201` — 12 accepted in 70 attempts.
- `uv run pidfactory validate --run runs/diagnostic_pilot_balanced_20261201` — **VALIDATION PASS**, 12 tasks and 6 pair variants checked from saved artifacts.

A CLI issue found during this work was fixed: unset option defaults had overridden values in `--config` files (the pilot config asked for 12 but produced 10). CLI options now use `None` when not supplied, allowing the config to remain authoritative. An integration regression test covers configured seed/count.

## Implemented in this increment

- Added an opt-in `diagnostic_v3` profile and a machine-readable 15-item capability catalog.
- Added requested capability metadata and task-level primary/secondary capability labels.
- Capability requests guide pattern and question-family selection; candidates are rejected if the actual executable question family cannot support the requested capability. Failed attempts retry the same requested capability until an item is accepted.
- Counterfactual requests require an actual bypass mutation pair; ordinary targeted questions no longer get silently replaced by incidental counterfactual questions.
- Added bounded per-family Boolean answer-class balancing. Impossible balance is explicitly counted as a relaxed quota.
- Fixed mirrored layout-pair rendering to compute a fresh frame from the mirrored geometry.
- Preserved `legacy_v1` and `expanded_v2` as selectable profiles.

This remains a preference/contract layer over the existing motif and question implementation. It is not yet a general capability-conditioned graph synthesizer.

## Pilot measurements

- 12 accepted base tasks; 70 attempts; 58 rejections (33 answer-class quota misses, 25 layout infeasible).
- 5 distinct patterns and 4 question families: bypass 5, path 4, crossing 2, direct 1.
- Typed topology analysis reports 9 topology classes among 12 task graphs; 5 layout variants and 1 topology-counterfactual variant were accepted.
- Requested capability coverage: crossing/junction 2, directional 2, multi-hop 2, constrained reachability 2, compositional logic 2, counterfactual 1, layout invariance 1.
- Accepted Boolean counts: bypass true 2 / false 3; crossing true 2 / false 0; direct true 1 / false 0; path true 1 / false 0. The crossing quota was relaxed once after the bounded search. Small sample sizes and structural feasibility mean this pilot is not a balanced benchmark; the residual bias is visible in the manifest.
- The pilot contains no model predictions and no accuracy result.

The family totals and quota relaxation show why answer balancing must be evaluated on completed artifacts, rather than inferred from a configured option. This early pilot lacked false crossing examples; later focused construction and validation in `diagnostic_pilot_crossing_fix_20261201` produced both classes (see the follow-up audit). It remains an early, unbalanced pilot.

## Question examples (from saved task records)

- **Provisional easy (local operation):** “Is V-4433 directly joined to P-4434 by a single drawn process pipe (with no component in between)?” → `true`.
- **Provisional medium (multi-hop path length):** “On the shortest depicted process-piping route following the arrows, how many pipe segments connect IN-2873 to OUT-2878? Give an integer.” → `6`.
- **Provisional hard (constrained reachability):** “Is there a depicted process-piping route from IN-780 to OUT-784 that does not pass through J-783?” → `false`.
- **Crossing/junction:** “Do the process lines connect at marker J-8110?” → `true`.

These easy/medium/hard bins are provisional descriptions of the operation type, not calibrated labels or independent visual/structural/logical difficulty axes. Examples demonstrate executable question/answer emission, not independent human answerability or capability isolation. The current task difficulty record remains the repository's existing feature set.

## Native-resolution image inspection

Inspected these PNGs directly at 1600 × 1000:

- `runs/diagnostic_pilot_capability_gated_20261201/diagrams/split_merge-8109.png` and its mirror `runs/diagnostic_pilot_capability_gated_20261201/pairs/split_merge-8109-mirror.png` — labels and frame are visible; relation is a same-graph layout change.
- `runs/diagnostic_pilot_capability_gated_20261201/diagrams/bypass-1600.png` — two paths are distinguishable and the avoid-tag is visible.
- `runs/diagnostic_pilot_capability_gated_20261201/diagrams/multi_stage-5487-rw24a25cfb.png` — native-image reinspection found no overlapping label; saved report has zero fatal violations. The earlier overlap statement was an inspection error and is withdrawn.

The file names above refer to an earlier validated gated pilot with the same renderer/config dimensions; all pilot runs are distinct and retained under ignored `runs/`. These inspections are internal visual checks only. No blind human or qualified engineering review was performed.

## Limitations and next gates

1. Continue balanced crossing and other Boolean examples under exact operation-level targeting; early crossing fixes are recorded in the follow-up audit.
2. Implement question-specific structural and logical difficulty features and visual-geometry measures; do not relabel current complexity as calibrated difficulty.
3. Expand executable operations only with precise route semantics and independent recomputation.
4. Strengthen raster QA for tag collisions and provide route/edge/junction evidence, especially for negative all-path questions.
5. Extend counterfactual and distractor pairs, checking graph change, visible change, answer relation and independent image answerability.
6. Create blind review packets and collect real reviewer judgments before calling tasks human-validated.
7. Keep M19.3 blocked on absent historical inputs; no cloud setup, model download or inference was performed here.

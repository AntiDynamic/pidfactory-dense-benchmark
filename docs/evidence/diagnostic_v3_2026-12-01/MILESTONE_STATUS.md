# Capability-directed upgrade status

Date: 2026-12-01. Base commit: `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5` on `feature/m18-compositional-grammar`.

## Historical M19.3

The exact historical M19.3 experiment is **BLOCKED** on this laptop because `runs/m14_main42` is unavailable. The tracked M19.3 and M19.2 freeze SHA mismatches are documented in the Phase 1 migration audit. Freeze files and historical reports were not edited. New `diagnostic_v3` runs are separate experiments and do not substitute for M19.3.

## Completed implementation increment

An opt-in `diagnostic_v3` profile now provides a 15-capability catalog, requested-capability pattern/family targeting, primary/secondary task labels, actual-family compatibility checks, explicit requested-capability provenance, bounded Boolean answer-class balancing with recorded relaxation, and a regression test for CLI config values being overridden by unspecified CLI defaults. Targeted counterfactual requests now require actual topology-pair construction. A mirrored-layout frame bug was fixed. `legacy_v1` and `expanded_v2` remain selectable.

Operation-level oracle allowlists now constrain diagnostic question selection; tasks record the requested capability as their primary label. Configurations requesting a capability without an executable operation fail fast. Layout-invariance targets must produce a layout pair. This is still a bounded enhancement over existing motifs and templates, not a general constructive capability-first synthesizer. It does not guarantee question-specific visual/structural/logical difficulty targets, and the present questions do not isolate capabilities by themselves.

## Current validation evidence

- `uv sync --locked --dev` completed; no large dependencies or models were downloaded.
- `uv run ruff check src tests` passed.
- `uv run ruff format --check src tests` passed.
- `uv run mypy src` passed for 41 source files.
- `uv run pytest -m 'not slow'`: **183 passed, 21 deselected** in 365.41s.
- Fresh diagnostic pilot `runs/diagnostic_pilot_balanced_20261201`: 12 accepted in 70 attempts; saved-byte validation passed 12 tasks and 6 pair variants.
- Pilot has 5 patterns, 4 question families and 9 typed topology classes among 12 task graphs; 5 layout variants and 1 topology-counterfactual variant accepted.
- Bounded balancing relaxed the crossing-family quota once. Crossing answers are 2 true / 0 false; bypass answers are 2 true / 3 false. The sample remains too small and imbalanced for benchmark claims. Full counters and rejected candidate counts are recorded in the ignored run manifest.
- Native-resolution PNGs were inspected directly. The previously cited rewrite-heavy example was rechecked and does **not** show the reported label overlap; that earlier statement was an inspection error. A separate raster-audit defect involving labels over arrowheads was reproduced and fixed with a negative regression test. Review remains internal only; no independent blind or qualified engineering review occurred. See [P0_FOLLOWUP_AUDIT.md](P0_FOLLOWUP_AUDIT.md).
- Current operation-targeted run `runs/diagnostic_pilot_primary_routed_20261201`: 12 accepted in 17 attempts; saved-byte validation passed 12 tasks and 6 pair variants. It produced 10 typed topology classes, both crossing answers, both branch-comparison answers, and one answer-changing topology pair. Its 5 rejected candidates were layout-infeasible (3 had no applicable question operation; 2 failed geometry checks). Shortcut screening found no flags across 18 scored items, which does not establish visual necessity. See [OPERATION_TARGETED_PILOT.md](OPERATION_TARGETED_PILOT.md) and [CAPABILITY_COVERAGE.md](CAPABILITY_COVERAGE.md).
- Blind-review export contains 18 neutral image/question records. Reviewer responses are pending; no human signoff is claimed.

Detailed commands, question examples, measurements, visual inspection and limitations: [DIAGNOSTIC_PILOT.md](DIAGNOSTIC_PILOT.md).

## Earlier pilot evidence retained

- `runs/diagnostic_baseline_20261201`: legacy offline baseline, 12 tasks; saved-byte validation passed 12 tasks and 8 pair variants (mock only).
- `runs/diagnostic_pilot_20261201`: 12 generated, then validation found an out-of-frame/cropped mirror pair; retained as a failed run.
- `runs/diagnostic_pilot_framed_20261201`: 12 generated; saved-byte validation passed 12 tasks and 10 pair variants after frame correction. Internal inspection only.
- `runs/diagnostic_pilot_capability_gated_20261201`: first capability-gated 12-task version; saved-byte validation passed 12 tasks and 6 pair variants. Its predecessor implementation allowed capability/question-family mismatches; it is superseded by `diagnostic_pilot_balanced_20261201` and retained without alteration.
- `runs/diagnostic_pilot_targeted_20261201` and `runs/diagnostic_pilot_targeted_v2_20261201`: retained intermediate runs that exposed CLI config override and capability-family mismatch issues; not benchmark evidence.

## Open work and restrictions observed

Question-specific three-axis difficulty; exact quotas for every answer stratum; constructive graph contracts and path-depth ladders; extended executable operations; visual checks beyond label-versus-route/arrow masks; route/edge evidence and negative all-path evidence; broader controlled pairs; blind human review; final train/development/test grouping; cloud Transformers adapter; and real model evaluation remain open. No cloud session, model download, inference, paid call, publication, push or main-branch change occurred. The current run contains no model predictions.

M19.3 remains separately blocked on unavailable original input artifacts. Do not edit old freezes or reinterpret any new run as historical evidence.

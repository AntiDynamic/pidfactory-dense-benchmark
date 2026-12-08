# Compact Industrial Layout Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement task-by-task with test-driven development.

**Goal:** Deliver the first offline, visually inspectable compact-layout increment before changing question selection or spending API credits.

**Architecture:** Add an opt-in layout profile to the existing industrial-region builder. Derive column widths and row clearances from the actual module contents, keeping its typed graph and existing default layout unchanged. Generate bounded matched baseline/compact examples and preserve every validation gate.

**Tech Stack:** Python 3.13, existing NetworkX/Pydantic/CairoSVG/Pillow stack.

**Spec:** `docs/DENSE_GENERATION_PROPOSAL.md`; user has now prioritized image generation and viewing results before further work.

## Global Constraints

- No model API calls or API spending in this increment.
- Preserve original folder and frozen artifacts; work on a feature branch in the new private repository.
- Deterministic generation; never relax validation to improve yield.
- Preserve typed process, utility, measurement and signal semantics.
- Keep answer-bearing outputs in ignored local run directories.

## Review Focus

- Unequal module lengths must not all inherit the longest module width.
- Instrument stacks and bypass channels need explicit vertical clearance.
- Changing layout must preserve semantic graph content and oracle answers.
- Existing default generation must remain byte-compatible.
- Failed attempts and exhausted cells must be recorded with finite retry budgets.

### Task 1: Content-sized floorplanning

Files: modify `src/pidfactory/domain/industrial_network.py`; create `tests/unit/test_compact_industrial_layout.py`.

Interface: `build_industrial_region_network_v4(..., layout_profile: Literal['legacy', 'compact_v1'] = 'legacy') -> DiagramGraph`.

- [x] Add failing tests for unchanged default behavior, semantic equivalence, smaller module-aware canvas, finite coordinates, effective row and column metadata, and invalid profile rejection.
- [x] Run the tests and confirm the new-profile tests fail before implementation.
- [x] Derive each column's width from the regions in that column and row centers from branch and instrumentation extents. Keep branch equipment spacing and port contracts intact.
- [x] Run new tests and existing graph/port tests. Exercise actual saved-image validation on compact candidates.

### Task 2: Bounded matched gallery and visual review

Files: create `scripts/generate_compact_layout_gallery.py`, supporting tests, and `docs/COMPACT_LAYOUT.md`.

Interface: offline command accepts output directory, seed, samples per cell, and max attempts; writes saved PNG/SVG/graph/validation, matched baseline, contact sheet, and manifest with deficits.

- [x] Add failing tests for argument bounds and no-overwrite behavior.
- [x] Implement two architectures and three component bands (25/50/100 objects), three samples per cell by default; finite retries; fail reporting rather than silently lowering difficulty.
- [x] Validate each accepted candidate through all existing artifact layers using an existing executable question only as a validation witness. Do not claim upgraded question sampling.
- [x] Generate native images, inspect baseline/compact comparisons, and record actual metrics, accepted cells, and limitations.
- [x] Run focused tests, formatting/lint/type checks, request branch review, fix material findings, commit, open PR, and merge as already authorized.

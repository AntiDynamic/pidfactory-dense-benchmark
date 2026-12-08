# Verification evidence — 2026-11-23

This file records commands actually run in the workspace. Exit codes are from the local PowerShell session. All commands were offline except dependency installation from the locked package index during `uv sync`.

## Environment

| Item | Value |
|---|---|
| OS | Windows 11 (`Windows-11-10.0.26300-SP0`) |
| Python | 3.13.17 |
| uv | 0.13.9 |
| git | 2.56.0.windows.4 |
| gh | 2.105.0, authenticated as `priyanshuchawda` |
| Generator | 0.1.0 |
| Key libraries | cairosvg 2.9.1, networkx 3.7, pillow 13.0.0, pydantic 2.14.4, pyyaml 6.0.4, rich 14.3.4, svgwrite 1.4.3, typer 0.29.2 |
| Networked model calls | none |
| API spend | USD 0.00 |

## Quality gates

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | Resolved and checked 39 packages |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 74 files already formatted |
| `uv run mypy` | 0 | Success, 26 source files |
| `uv run pytest -q` | 0 | 47 passed |
| `uv run pidfactory doctor` | 0 | Cairo PNG smoke OK, offline suitability PASS |
| `uv run pidfactory self-test` | 0 | Seed replay and SVG/PNG render passed for all six patterns |
| `uv run pidfactory --help` | 0 | All documented commands listed |
| `python -m pidfactory --help` | 0 | Module entry point works via integration test |

Test suites are split into `tests/unit`, `tests/property`, `tests/integration`, and `tests/negative`. Negative tests mutate real generated graphs, questions, SVG strings and PNG bytes; they do not merely assert that a mock was called.

## Reproducibility

| Command | Exit | Artifact |
|---|---:|---|
| `uv run pidfactory demo --offline --seed 42 --out runs/demo_42a` | 0 | accepted 12/12 |
| `uv run pidfactory demo --offline --seed 42 --out runs/demo_42b` | 0 | accepted 12/12 |
| `uv run pidfactory demo --offline --seed 43 --out runs/demo_43` | 0 | accepted 12/12 |

| Run | Semantic hash | Render hash | Families |
|---|---|---|---:|
| `demo_42a` | `1b8e138a95dac80b81f3fda558892acf76fa215a667600f8a987ba57fa7c392e` | `a09b5d19c0a729c0bea348966c2eed41471c0ca2fb8b10b2ce3ae3221c6a4076` | 6 |
| `demo_42b` | `1b8e138a95dac80b81f3fda558892acf76fa215a667600f8a987ba57fa7c392e` | `a09b5d19c0a729c0bea348966c2eed41471c0ca2fb8b10b2ce3ae3221c6a4076` | 6 |
| `demo_43` | `1bc257463eb1bac2e6cae19752cc2a50ccf9297fdbccb1d317197c4bb5958769` | `561f0abda8adfebb369259f6a6ba190db832aa879be5c67fc3207d51f5aad906` | 7 |

Same seed reproduced both canonical hashes exactly. The different seed produced different hashes and different family coverage.

## 30-task run and independent validation

| Command | Exit | Result |
|---|---:|---|
| `uv run pidfactory generate --config examples/config.yaml --seed 42 --count 30 --out runs/sample` | 0 | 30 accepted in 31 attempts |
| `uv run pidfactory validate --run runs/sample` | 0 | VALIDATION PASS, 30 tasks checked |
| `uv run pidfactory evaluate --run runs/sample --provider mock --out runs/sample/evaluations/mock` | 0 | label MOCK, scored 12/30, accuracy 0.500 |
| `uv run pidfactory report --run runs/sample` | 0 | `runs/sample/report/index.html` |
| `uv run pidfactory validate --run runs/demo_42a` | 0 | VALIDATION PASS, 12 tasks checked |
| `uv run pidfactory report --run runs/demo_42a` | 0 | `runs/demo_42a/report/index.html` |

`runs/sample/manifest.json` recorded:

- attempts 31, accepted 30, rejected 1 (`near_duplicate`), max attempts 120.
- family counts: branch 5, bypass 1, control 1, count 8, crossing 4, direct 4, instrument 1, path 2, tag 4.
- pattern counts: bypass 6, crossing 5, exchanger_bypass 4, measurement_control 5, split_merge 5, transfer 5.
- diversity: 30 distinct graphs, 6 patterns, 9 question families.
- semantic hash `18587e95b5dc3bd000da6ba3a88cfe934e996f54ce98065cfca664276c0f7056`.
- render hash `8bca94c10b1e4085414294fc2eaccb1feaddc8f8cd4bf92abcaff7bde7ec9183`.
- one layout-invariant pair (`answer_equal: true`, graph hash equal) and one topology counterfactual (`answer_equal: false`, changed edges `L004`, `L005`).

The mock evaluation deliberately produced 5 scoring states. Scored denominator 12/30 is expected: with five deterministic branches, only correct and incorrect count as scored.

## Image audit

A contact sheet containing one generated PNG for each of the six patterns was produced at `docs/evidence/contact_sheet.png` (source script output: `runs/visual_audit/contact_sheet.png`, 2100×960). Automated raster checks confirmed each PNG decodes at 1600×1000, is nonblank, and keeps all label boxes inside the frame. SVG geometry checks confirmed all tags are present, junction/crossing markers match the graph, and process/signal styles are distinguishable.

**Limitation:** the coding agent's image-reading tool reported that this model does not support image input. Therefore no human-equivalent visual legibility sign-off was performed by the agent. The contact sheet is committed for human review; OCR was not used as a substitute. This remains an open acceptance item.

## Defects found and fixed during verification

1. `stage_seed` initially derived its integer from the first eight bytes of the canonical JSON payload, so different stages and sample indices collided. It now derives the seed from the full SHA-256 digest. This was found by a property test and confirmed by seed replay.
2. `MockAdapter` branch 4 emitted a simulated request error with `status="ok"`, causing it to be scored as `invalid_response`. It now sets `status="error"` so request errors are counted separately.
3. Bypass/exchanger waypoints produced undeclared line crossings. Explicit waypoints were added so rendered crossing counts match graph declarations.
4. Counterfactual construction required exactly one non-terminal component on the main route; this was fixed so bypass topology pairs are generated instead of silently skipped.

## Known gaps

- No live provider SDK adapter is bundled; guarded live commands fail before network use.
- No evaluation cache, retries/backoff, or cost estimation beyond the explicit cap guard is implemented.
- Human visual audit and external domain-review coverage are not complete.
- No claim is made about ISO/ISA/DEXPI compliance, industrial safety, or real-plant deployment.

## Milestone 2 — saved-run integrity and honest diversity (2026-11-23)

This section supersedes the earlier validation claims where they conflict. It records work actually executed after the prompt-author review.

### Implemented modules

- `src/pidfactory/oracle_registry.py` — fail-closed registry for all 9 families; typed argument/reference checks, independent reachability cross-check, answer-type/accepted-answer/evidence verification.
- `src/pidfactory/runverifier.py` — verifies **persisted bytes only** first (manifest self-hash, graph/SVG/PNG hashes, SVG structure and endpoint anchors, PNG decode/scale/contrast, oracle recomputation, task integrity, path containment, pair consistency); regeneration is a secondary cross-check. Never modifies submitted inputs.
- `src/pidfactory/diversity.py` — tag-distinct vs typed-topology-distinct counts; WL-4 bucketing confirmed by NetworkX typed `MultiDiGraph` isomorphism.
- `src/pidfactory/render.py` — stable `data-*` IDs for glyph/port/edge/junction/label; `benchmark_clean` (model-facing) and `audit_preview` (diagnostic) profiles; compact legend; no pattern/seed/task/difficulty/oracle/answer text in clean output; neutral crossing marker; no long text inside glyphs.
- CLI: `validate` and `validate_impl` now call `verify_run`; added `analyze-diversity`, `--image-profile`, `--debug-overlays`.

### Commands actually run (all exit 0 unless stated)

| Command | Exit | Result |
|---|---:|---|
| `uv run ruff format .` | 0 | 82 files unchanged/formatted |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run mypy src/pidfactory` | 0 | Success, 29 source files |
| `uv run pytest -q` | 0 | **76 passed** (was 47) |
| `uv run pidfactory doctor` | 0 | Offline suitability PASS |
| `uv run pidfactory self-test` | 0 | All six patterns replay/render |
| `uv run pidfactory generate --seed 42 --count 12 --out runs/milestone2` | 0 | 12/12 accepted in 12 attempts |
| `uv run pidfactory validate --run runs/milestone2` | 0 | 12 tasks + 2 pair variants checked |
| `uv run pidfactory demo --offline --seed 42 --out runs/demo2` | 0 | offline, mock only |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/final` | 0 | 30/30 accepted in 31 attempts |
| `uv run pidfactory validate --run runs/final` | 0 | 30 tasks + 2 pair variants checked |
| `uv run pidfactory analyze-diversity --run runs/final` | 0 | 30 tag-distinct, **6 topology-distinct** |
| `uv run pidfactory evaluate --run runs/final --provider mock --out runs/final/evaluations/mock` | 0 | MOCK, scored 12/30, accuracy 0.500 |
| `uv run pidfactory report --run runs/final` | 0 | `runs/final/report/index.html` |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/replay` | 0 | deterministic replay |
| replay hash comparison | 0 | semantic and render hashes identical to `runs/final` |
| `uv run python scripts/contact_sheet.py --run runs/final --out docs/evidence/contact_sheet.png` | 0 | human-review sheet regenerated |

Artifacts: `runs/final/manifest.json`, `runs/final/tasks.jsonl`, `runs/final/pairs.jsonl`, `runs/final/graphs/`, `runs/final/diagrams/`, `runs/final/pairs/`, `runs/final/validation_report.json`, `runs/final/diversity.json`, `runs/final/evaluations/mock/metrics.json`, `runs/final/report/index.html`, `docs/evidence/contact_sheet.png`.

`runs/final/manifest.json` recorded: semantic hash `18587e95b5dc3bd000da6ba3a88cfe934e996f54ce98065cfca664276c0f7056`; render hash `77490ea9894d4d3d0bf55161e2cb0b957f0593b046a1c3e892e27d352180bc85`; 9 families; 6 patterns; 1 `near_duplicate` rejection.

### Adversarial regressions added

`tests/negative/test_oracle_registry.py` (9 tests) and `tests/negative/test_run_verifier.py` (15 tests) cover: flipped PNG pixel, altered SVG path endpoint, deleted valve glyph, replaced displayed tag, deleted junction marker, changed saved oracle answer, corrupted paired variant, `../` image path, missing artifact, manifest tamper, every unknown/mistyped oracle program, flipped booleans, forged accepted answers, and missing structured IDs. Each asserts a named code from `verify_run`/`validate_oracle`; all pass.

### Key measured finding (pseudoreplication)

With 30 accepted tasks, `tag_distinct_graph_count = 30` but `topology_distinct_graph_count = 6` (class sizes 6/5/5/5/5/4). The earlier claim of "30 distinct graphs" was tag-bearing and **must not** be read as structural diversity. Compositional rewrites to raise the topology count are still open.

### Visual fixes implemented vs still open

Implemented: removed `pattern=...` and all generator metadata from model-facing images; compact full legend on every page; compact safety notice; neutral open-marker crossing in clean profile (no red-X shortcut); no text inside glyph interiors; tags rendered outside glyphs; stable SVG IDs; explicit endpoint validation.

Open: no human-equivalent visual sign-off was possible in this session — the image-reading tool reported that this model does not support image input. The regenerated contact sheet is committed for human inspection; OCR was not used as a substitute. Spacious teaching layout, type-aware routing for rewritten graphs, and signal-line/tag collision review remain unverified visually.

### Evaluation and cost status

**MOCK only.** No provider credentials, no live API requests, USD 0.00 spend, zero real models evaluated. No frontier-model accuracy claim is made.

### Next highest risk

Raise typed topology diversity beyond the six fixed motifs via documented bounded rewrite operators, then validate that rewrites preserve oracle grounding and legibility.

## Milestone M0 — correct typed multigraph topology comparator (2026-11-23)

Reproduced the reported defect directly in this runtime: NetworkX 3.7 calls `edge_match` with `{0: {'kind': 'process_pipe'}}`, so the prior predicate compared `None == None` and reported two graphs with different edge kinds as isomorphic. Added 9 adversarial tests in `tests/unit/test_topology_isomorphism.py` before the fix; 3 failed as expected.

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | 39 packages checked |
| `uv run ruff check .` / `ruff format --check .` / `mypy src/pidfactory` | 0 | clean, 29 source files |
| `uv run pytest -q` | 0 | **85 passed** (76 + 9 new) |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/next_30` | 0 | 30 accepted in 31 attempts |
| `uv run pidfactory validate --run runs/next_30` | 0 | 30 tasks + 2 pair variants |
| `uv run pidfactory analyze-diversity --run runs/next_30` | 0 | 30 tag-distinct, **6 topology-distinct** (unchanged) |

The corrected comparator keeps 6 classes (sizes 6/5/5/5/5/4) because the six seed motifs genuinely differ. The old comparator was nevertheless invalid: it could not distinguish a pipe from a signal edge. `runs/next_30/manifest.json` and `diversity.json` now store per-class representative and member task IDs. See ADR-008 for the documented structural semantics.

## Milestone M1 — bounded typed rewrite grammar (2026-11-23)

### Implemented modules

- `src/pidfactory/domain/rewrites.py` — five typed rewrite operators with declared preconditions, engineering assumptions, deterministic `(seed, attempt, rewrite_index)` substreams, bounded attempt/dependency closure, postcondition checks (unique IDs, no dangling endpoints, recomputed port occupancy) and hash-chained `RewriteRecord` provenance. Accepted and rejected records are both saved in graph metadata and task provenance.
- `src/pidfactory/domain/complexity.py` — computes component/junction/connection counts, process/signal counts, instrument count, max process out-degree, enumerated path multiplicity, crossing count, route length and an easy/moderate/hard band from the **final** semantic graph and geometry.
- `src/pidfactory/domain/grammar.py` — coverage-driven pattern choice, isolated rewrite-depth RNG stream, `compose_graph_detailed()`; `compose_graph()` keeps the old fixed-motif default.
- `src/pidfactory/domain/schema.py` — `DiagramGraph.with_computed_occupancy()` recomputes typed port occupancy from connections; `validate_graph()` gained `invalid_port_occupancy`.
- `src/pidfactory/runverifier.py` — checks rewrite-history length/contents/terminal hash and recomputes manifest `counts` and `diversity` fields from saved bytes; new codes `rewrite_history_mismatch`, `rewrite_record_invalid`, `rewrite_terminal_hash_mismatch`, `manifest_count_mismatch`, `manifest_diversity_mismatch`.
- `src/pidfactory/pairs.py` — counterfactual pairs are derived from process-graph sources/sinks, so they also work on operator-generated bypass graphs; pair tasks carry rewrite and complexity provenance.
- `src/pidfactory/tasks.py` / `task_schema.py` / `cli.py` / `config.py` — rewrite config, metadata and CLI flags (`--rewrite-steps-min/max`, `--max-components`, `--rewrite-operators`, `--fixed-motifs`), safe regeneration of a prior run directory, and saved complexity/rewrite summaries.

### Commands actually run (all exit 0)

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | 39 packages checked |
| `uv run ruff format .` / `ruff check .` / `mypy src/pidfactory` | 0 | clean, 31 source files |
| `uv run pytest -q` | 0 | **102 passed** (85 + 13 rewrite/negative/verifier tests) |
| `uv run pidfactory doctor` | 0 | Cairo smoke OK, offline suitability PASS |
| `uv run pidfactory self-test` | 0 | all six patterns replay/render |
| `uv run pidfactory demo --offline --seed 42 --out runs/m1_demo_42` | 0 | 12/12 accepted |
| `uv run pidfactory demo --offline --seed 43 --out runs/m1_demo_43` | 0 | 12/12 accepted |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/m1_42` | 0 | 30 accepted in 34 attempts |
| `uv run pidfactory validate --run runs/m1_42` | 0 | 30 tasks + 2 pair variants, all new cross-checks pass |
| `uv run pidfactory analyze-diversity --run runs/m1_42` | 0 | 30 tag-distinct, **16 topology-distinct** |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/m1_42_replay` | 0 | deterministic replay |
| replay hash comparison | 0 | semantic `3e78c443…` and render `18a31242…` identical |
| `uv run pidfactory generate --seed 43 --count 30 --out runs/m1_43` | 0 | 30 accepted in 32 attempts; different hashes |
| `uv run pidfactory evaluate --run runs/m1_42 --provider mock --out runs/m1_42/evaluations/mock` | 0 | MOCK, scored 12/30, accuracy 0.500 |
| `uv run pidfactory report --run runs/m1_42` | 0 | `runs/m1_42/report/index.html` |
| `uv run python scripts/contact_sheet.py --run runs/m1_visual_audit --out docs/evidence/contact_sheet_m1.png --columns 4` | 0 | 2080×2928 human-review sheet |

### Measured results

`runs/m1_42/manifest.json`: 30 accepted / 34 attempts, 4 rejections (3 `junction_not_rendered`, 1 `near_duplicate`). Family counts: branch 7, bypass 1, control 2, count 6, crossing 4, direct 3, instrument 1, path 3, tag 3. Rewrites: 30 operator applications (isolation valve 10, control valve 7, bypass 8, measurement association 3, control-loop completion 2), depth histogram 1:8 / 2:13 / 3:9, complexity bands moderate 19 / hard 11. Topology classes: 30 tag-distinct, 16 topology-distinct (sizes 6, 5, 5, 2, then twelve singletons). Pairs: one layout-invariant (`answer_equal: true`) and one topology counterfactual (`answer_equal: false`).

### New adversarial coverage

`tests/unit/test_rewrites.py` (8 tests) and `tests/negative/test_rewrite_negative.py` (5 tests) cover every operator having a legal host, deterministic replay, hash/provenance fields, topology change, bounded depth/max-components, unknown operator rejection, complexity measured from the final graph, counterfactual pairing of rewritten bypasses, tampered occupancy, precondition failure, zero-step baseline, invalid operator config and invalid step bounds. `tests/negative/test_run_verifier.py` grew from 15 to 19 tests, adding task-history tamper, forged graph rewrite record, manifest count cross-check with a valid self-hash, and manifest diversity cross-check.

### Known gaps and next risk

Structural diversity is still bounded by the five operators and three seed motifs that can host them; `bypass`, `split_merge` and `exchanger_bypass` usually have no legal inline host and remain fixed motifs. Route planning is still hint-based, so rewritten graphs can need visually awkward waypoints; type-aware layout/routing is Milestone M2. Question families remain imbalanced (bypass and instrument are rare). Human visual sign-off is still open (the coding agent cannot view images), live evaluation remains MOCK/USD 0.00, and no ISO/ISA/DEXPI or industrial-deployment claim is made.

## Milestone M2 — topology-aware layout and stable crossing declarations (2026-11-23)

### Implemented modules

- `src/pidfactory/layout/planner.py` — `plan_boxes()` now places high process-degree hubs first, keeps reviewed hint positions where possible, and searches a bounded deterministic offset ladder (junction hints are obstacles) to remove component overlaps.
- `src/pidfactory/layout/routing.py` — up to 41 deterministic orthogonal route alternatives per edge, scored by component-interior hits, crossing preservation, length and bends; `reconcile_crossing_declarations()` aligns `crossing_ids` to the drawn geometry and records `intended_crossing_count` as a stable routing intent.
- `src/pidfactory/pipeline.py` — `prepare_graph_geometry()` runs before question generation so crossing questions can only reference markers present in the final drawing; probe and final render use the same routing intent.
- `src/pidfactory/tasks.py` / `pairs.py` — reconcile main and counterfactual variant graphs; count `crossing_reconciliations` in the manifest.
- `src/pidfactory/runverifier.py` — new `crossing_declaration_mismatch` code recomputes geometry from saved bytes and compares declared vs rendered crossing ids.

### Commands actually run (all exit 0)

| Command | Exit | Result |
|---|---:|---|
| `uv run ruff format .` / `ruff check .` / `mypy src/pidfactory` | 0 | clean, 31 source files |
| `uv run pytest -q` | 0 | **107 passed** (102 + 5 layout/verifier tests) |
| `uv run pidfactory doctor` | 0 | offline suitability PASS |
| `uv run pidfactory self-test` | 0 | all six patterns replay/render |
| `uv run pidfactory demo --offline --seed 42 --out runs/m2_demo_42` | 0 | 12/12 accepted |
| `uv run pidfactory demo --offline --seed 43 --out runs/m2_demo_43` | 0 | 12/12 accepted |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/m2_42` | 0 | 30 accepted in 31 attempts |
| `uv run pidfactory validate --run runs/m2_42` | 0 | 30 tasks + 2 pair variants |
| `uv run pidfactory analyze-diversity --run runs/m2_42` | 0 | 30 tag-distinct, **18 topology-distinct** |
| `uv run pidfactory generate --seed 42 --count 30 --out runs/m2_42_replay` | 0 | deterministic replay |
| replay hash comparison | 0 | semantic `536b1a6e…` and render `fe74824f…` identical |
| `uv run pidfactory generate --seed 43 --count 30 --out runs/m2_43` | 0 | 30 accepted in 30 attempts, 17 topology classes |
| `uv run pidfactory evaluate --run runs/m2_42 --provider mock --out runs/m2_42/evaluations/mock` | 0 | MOCK, scored 12/30, accuracy 0.500 |
| `uv run pidfactory report --run runs/m2_42` | 0 | `runs/m2_42/report/index.html` |
| `uv run python scripts/contact_sheet.py --run runs/m2_visual_audit --out docs/evidence/contact_sheet_m2.png --columns 4` | 0 | 2080×2928 human-review sheet |

### Measured before/after (seed 42, 30 tasks)

| Metric | M1 | M2 |
|---|---:|---:|
| Attempts for 30 accepted | 34 | 31 |
| `junction_not_rendered` / `unintended_junction` rejections | 3 | 0 |
| Topology-distinct graphs | 16 | 18 |
| Component-box overlaps | 10 | 0 |
| Segment-through-box intersections | 52 | 15 |
| Rendered non-junction crossings | 2 | 5 |

`runs/m2_42/manifest.json`: 30 accepted / 31 attempts, one `near_duplicate` rejection; crossing reconciliation statuses 26 unchanged, 3 removed, 1 added. Family counts: branch 6, bypass 1, control 2, count 6, crossing 4, direct 4, instrument 1, path 2, tag 4. Complexity bands: 18 moderate, 12 hard. Pairs: one layout-invariant, one topology counterfactual.

### Visual and evaluation status

Component overlaps are eliminated and pipe-through-component intersections fell by ~71%. Remaining intersections are on two seed crossing-path waypoints and dense rewritten measurement-control bypass lanes; they are recorded for human visual review (ADR-005 still open). No OCR or image-input sign-off was performed by the agent. Live evaluation remains unimplemented: MOCK only, zero real models, USD 0.00 spend.

### Next highest risk

Question-family imbalance (bypass 1, instrument 1, control 2 in 30 tasks) and the absence of first-class paired scoring. Milestone M3 must enforce per-family quotas and evaluate both members of each pair with a shared answer-key contract.

## Milestone M3 — equal family quotas and first-class paired scoring (2026-11-23)

### Implemented modules

- `src/pidfactory/domain/family_quota.py` — pure equal-integer-share targets, largest-deficit preference with canonical tie-break, and a bounded `FamilyQuotaState` that retries only when the preferred family still has a deficit and the produced family is already at/above target (`MAX_QUOTA_MISS_STREAK = 5`).
- `src/pidfactory/oracle.py` — `generate_question(..., preferred_family=...)` tries the quota family first, then falls back to the original deterministic rotated order; an inapplicable family never becomes an invalid question.
- `src/pidfactory/config.py` / `cli.py` — `balance_families` config field and `--balance-families/--no-balance-families` flag (default off so prior deterministic runs and `--fixed-motifs` stay reproducible).
- `src/pidfactory/tasks.py` — quota scheduling in the generation loop, `family_quota_miss` rejections, and a manifest `family_quota` block with targets/achieved/families_met.
- `src/pidfactory/evaluate.py` — `score_pairs()` reuses the base response from the main evaluation, scores the variant once, and writes `pair_scores.jsonl`, `pair_responses.jsonl`, `pair_metrics.json`; aggregates `relation_accuracy`, `both_correct_rate` and strict `pair_accuracy` by pair type.
- `src/pidfactory/runverifier.py` — recomputes quota targets/achieved/families_met from saved tasks and config with code `manifest_family_quota_mismatch`.
- `src/pidfactory/report.py` / `README.md` — unchanged report loader remains compatible; documentation now explains quota mode and the pair contract.

### Commands actually run (all exit 0)

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | 39 packages checked |
| `uv run ruff check .` / `ruff format --check .` / `mypy src/pidfactory` | 0 | clean, 32 source files |
| `uv run pytest -q` | 0 | **115 passed** (107 + 8 quota/pair/verifier tests) |
| `uv run pidfactory doctor` | 0 | offline suitability PASS |
| `uv run pidfactory self-test` | 0 | all six patterns replay/render |
| `uv run pidfactory demo --offline --seed 42 --out runs/m3_demo_42` | 0 | 12/12 accepted |
| `uv run pidfactory demo --offline --seed 43 --out runs/m3_demo_43` | 0 | 12/12 accepted |
| `uv run pidfactory generate --seed 42 --count 30 --balance-families --out runs/m3_42` | 0 | 30 accepted in 34 attempts |
| `uv run pidfactory validate --run runs/m3_42` | 0 | 30 tasks + 2 pair variants, quota cross-check passes |
| `uv run pidfactory analyze-diversity --run runs/m3_42` | 0 | 30 tag-distinct, **18 topology-distinct** |
| `uv run pidfactory generate --seed 42 --count 30 --balance-families --out runs/m3_42_replay` | 0 | deterministic replay |
| replay hash comparison | 0 | semantic `5de36bcf…` and render `5829e833…` identical |
| `uv run pidfactory generate --seed 43 --count 30 --balance-families --out runs/m3_43` | 0 | 30 accepted in 39 attempts, 18 topology classes |
| `uv run pidfactory evaluate --run runs/m3_42 --provider mock --out runs/m3_42/evaluations/mock` | 0 | MOCK main 12/30 accuracy 0.500; 2 pairs scored |
| `uv run pidfactory report --run runs/m3_42` | 0 | `runs/m3_42/report/index.html` |
| `uv run python scripts/contact_sheet.py --run runs/m3_visual_audit --out docs/evidence/contact_sheet_m3.png --columns 4` | 0 | 2080×2928 human-review sheet |

### Measured family balance (seed 42, 30 tasks)

| Family | M2 | M3 balanced |
|---|---:|---:|
| branch | 6 | 4 |
| bypass | 1 | 4 |
| control | 2 | 4 |
| count | 6 | 3 |
| crossing | 4 | 3 |
| direct | 4 | 3 |
| instrument | 1 | 3 |
| path | 2 | 3 |
| tag | 4 | 3 |

All 9 families met their equal target. The run used 34 attempts (3 `family_quota_miss`, 1 `near_duplicate`) and preserved 18 topology-distinct graphs. Seed 43 also met all 9 targets with 9 bounded quota misses. `family_quota_miss` is an honest rejection reason, not a hidden resample.

### Pair scoring result (mock only)

`runs/m3_42/evaluations/mock/pair_metrics.json`: 2 pairs, 2 scorable, `both_correct = 1`, `relation_accuracy = 1.0`, `strict_pair_accuracy = 0.5` (layout pair 0.0, topology counterfactual 1.0). Relation consistency is reported separately from per-task correctness; a correct relation with a wrong variant answer is not counted as a strict pair success. USD 0.00, zero real models.

### Next highest risk

Human visual sign-off is still open (ADR-005): the agent cannot inspect images. Live evaluation is blocked by absent authorization/credentials/audited adapter and no spend permission. Topology diversity remains capped at 18 classes for 30 tasks because three seed motifs have no legal inline host; M4 should polish reporting and explicitly list untested claims.

## Milestone M4 — reporting polish and final completion status (2026-11-23)

### Implemented modules

- `src/pidfactory/report.py` — adds saved-run validation status, typed-topology diversity, a per-family quota table, per-pair contract results, aggregate pair accuracy, and an explicit *Untested / unimplemented claims* section to `index.html`; `summary.json` gains `family_quota`, `pair_metrics`, `saved_run_validation_ok` and `untested_or_unimplemented_claims`.
- `README.md` — documents the new report sections and pair-contract interpretation.
- `tests/unit/test_report.py` — verifies the required disclosures and the empty-run failure path.

### Final gates actually run (all exit 0)

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | 39 packages checked |
| `uv run ruff check .` / `ruff format --check .` / `mypy src/pidfactory` | 0 | clean, 32 source files |
| `uv run pytest -q` | 0 | **117 passed** (115 + 2 report tests) |
| `uv run pidfactory doctor` | 0 | offline suitability PASS |
| `uv run pidfactory self-test` | 0 | all six patterns replay/render |
| `uv run pidfactory demo --offline --seed 42 --out runs/m3_demo_42` | 0 | 12/12 accepted |
| `uv run pidfactory demo --offline --seed 43 --out runs/m3_demo_43` | 0 | 12/12 accepted |
| `uv run pidfactory generate --seed 42 --count 30 --balance-families --out runs/m3_42` | 0 | 30 accepted / 34 attempts |
| `uv run pidfactory validate --run runs/m3_42` | 0 | 30 tasks + 2 pairs, saved bytes verified |
| `uv run pidfactory analyze-diversity --run runs/m3_42` | 0 | 30 tag-distinct, 18 topology-distinct |
| replay seed 42 | 0 | semantic `5de36bcf…` / render `5829e833…` identical |
| `uv run pidfactory generate --seed 43 --count 30 --balance-families --out runs/m3_43` | 0 | 30 accepted / 39 attempts, 18 topology classes |
| `uv run pidfactory evaluate --run runs/m3_42 --provider mock --out runs/m3_42/evaluations/mock` | 0 | MOCK only, USD 0.00, 2 pairs scored |
| `uv run pidfactory report --run runs/m3_42` | 0 | `runs/m3_42/report/index.html` with all disclosures |

### Final artifacts

`runs/m3_42/` (manifest, tasks, pairs, graphs, diagrams/png+svg, validations, evaluations/mock, report), `runs/m3_42_replay/`, `runs/m3_43/`, `runs/m3_demo_42/`, `runs/m3_demo_43/`, `runs/m3_visual_audit/diagrams/`, `docs/evidence/contact_sheet_m3.png`, `docs/DECISIONS.md` (ADR-001..013), `docs/VALIDATION_EVIDENCE.md`.

### Verified claims

Deterministic replay for seed 42 and a different seed 43; offline zero-key `doctor`, `self-test`, `demo`, `generate`, `validate`, `analyze-diversity`, `evaluate --provider mock` and `report` with no outbound calls; 117 offline tests including negative/corrupted fixtures; saved-byte verification including hashes, geometry, oracle recomputation, pairs, crossings and quota declarations; 9/9 family quotas met in the balanced seed-42 run; 30 tag-distinct and 18 typed-topology-distinct graphs; all mock evaluation labels `MOCK` with USD 0.00 and `real_models_evaluated = 0`.

### Untested or unimplemented claims

1. No human visual sign-off of rendered diagrams was recorded (ADR-005); contact sheets are provided for human inspection only.
2. No live provider model was called; there is no audited live SDK adapter, no credentials and no spend authorization. All accuracy numbers are mock and must not be read as VLM measurements.
3. No independent machine-vision proof of rendered geometry exists; SVG/PNG hash and coordinate checks are structural, not a substitute for human legibility judgement.
4. No ISO, ISA or DEXPI standards compliance, process-safety validation or industrial-deployment claim is made; this is a synthetic visual benchmark only.
5. Topology diversity remains bounded by six seed motifs and five typed rewrites; three motifs have no legal inline host, so 18 classes at 30 tasks is the measured ceiling for this grammar, not a universal limit.

No network calls or credentials were used in any command above.

## Milestones M5–M9 — visual gates, layout search, diversity evidence, shortcut screen and evaluation readiness (2026-11-24)

This section supersedes earlier M3 statements where they conflict (notably `MAX_QUOTA_MISS_STREAK = 5`, now 40, and the historical seed-42 hashes). All work below was offline except locked package-index resolution during `uv sync`. No provider credentials, outbound inference, paid request or human sign-off was used.

### Implemented modules

- `src/pidfactory/layout/quality.py` — typed `VisualViolation` / `VisualQualityReport`, fatal vs warning severities, raw-contact counts separated from classified violations, authorized port contacts, declared-crossing exemptions, and nearest-marker crossing-ID matching. Saved SVG bytes are the source of truth.
- `src/pidfactory/layout/routing.py` / `planner.py` / `geometry.py` — four deterministic layout candidates, adaptive capped port stubs, obstacle-aware orthogonal routes plus bounded A* fallback, label-placement retries, hard-constraint diagnostics and `LayoutError` / `layout_infeasible` rejection.
- `src/pidfactory/pairs.py` — a mirror is rejected unless it preserves crossing declarations and referenced markers, so layout-only pairs do not silently change visual evidence.
- `src/pidfactory/validate.py` / `pipeline.py` / `runverifier.py` / `tasks.py` — visual hard gates in generation and `validate`; per-image `visual_quality.json`; aggregate fatal/raw counts and layout/retry diagnostics in the manifest; saved-byte reclassification in `verify_run`.
- `src/pidfactory/reviewpack.py` / CLI `review-pack` — Pillow contact sheet, deterministic pixel measurements and `REVIEW.md` headed `HUMAN_SIGNOFF: PENDING`. `Image.get_flattened_data()` is used on Pillow 13 with a deprecated-`getdata()` fallback.
- `src/pidfactory/diversity.py` — class-size distribution plus `hard_negative_pairs` / examples: different typed-isomorphism classes sharing the same coarse `(components, junctions, connections)` signature.
- `src/pidfactory/oracle.py` — removed fake `layout_complexity`; added layout-invariant `structural_complexity`. Difficulty factors are explicitly a structural proxy.
- `src/pidfactory/shortcuts.py` / CLI `screen-shortcuts` — answer-token leakage, identifier leakage, absent visual regions and trivial family-majority checks. `task_schema.py` now declares marker-level regions so junction/crossing questions are not false-flagged.
- `src/pidfactory/evaluate.py` — `preflight_evaluation()` refuses live runs above the hard USD cap before any request; mock is always free. `preflight.json` and `metrics.json` persist the label and worst-case estimate.
- `src/pidfactory/report.py` — embeds difficulty-proxy distributions, shortcut findings, quota/pair contracts, validation status and untested claims in HTML and `summary.json`.
- `scripts/audit_saved_quality.py` / `scripts/multiseed_evidence.py` — reproducible saved-byte re-audit and multi-seed/holdout evidence generation.

### Final gates actually run (all exit 0 unless stated)

| Command | Exit | Result |
|---|---:|---|
| `uv sync --locked --dev` | 0 | 39 packages checked |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 103 files already formatted |
| `uv run mypy src/pidfactory` | 0 | Success, 35 source files |
| `uv run pytest -q` | 0 | **144 passed** in 254.88 s (negative/corrupted and metamorphic cases included) |
| `uv run pidfactory doctor` | 0 | Cairo PNG smoke OK, offline suitability PASS |
| `uv run pidfactory self-test` | 0 | all six patterns replay/render |
| `uv run pidfactory demo --offline --seed 42 --out runs/m9_demo42a` | 0 | offline demo |
| `uv run pidfactory demo --offline --seed 42 --out runs/m9_demo42b` | 0 | identical replay |
| `uv run pidfactory demo --offline --seed 43 --out runs/m9_demo43` | 0 | different seed, different hashes |
| replay hash comparison | 0 | seed 42 semantic `dbbab9fd…` / render `818b9bed…` identical in both runs; seed 43 semantic `0f564a3a…` / render `b8ea9158…` |
| `uv run pidfactory generate --seed 42 --count 18 --balance-families --out runs/m9_gen42` | 0 | 18 accepted in 31 attempts, 9/9 quotas |
| `uv run pidfactory validate --run runs/m9_gen42` | 0 | saved bytes, pairs, crossings and visual gates pass |
| `uv run pidfactory screen-shortcuts --run runs/m9_gen42` | 0 | `ok: true`, zero flags |
| `uv run pidfactory analyze-diversity --run runs/m9_gen42` | 0 | 18 tag-distinct, 12 topology-distinct, 28 hard-negative pairs |
| `uv run pidfactory review-pack --run runs/m9_gen42` | 0 | 20 images prepared, `HUMAN_SIGNOFF: PENDING` |
| `uv run pidfactory evaluate --run runs/m9_gen42 --provider mock --out runs/m9_gen42/evaluations/mock` | 0 | `MOCK`, scored 8/18, accuracy 0.500, USD 0.00 |
| `uv run pidfactory report --run runs/m9_gen42` | 0 | `runs/m9_gen42/report/index.html` and `summary.json` |
| `uv run python scripts/multiseed_evidence.py runs/evidence_release docs/evidence/multiseed.json` | 0 | 4 runs; holdout overlap 0 |
| targeted post-fix runs | 0 | 12 visual mutations, review pack, layout/mirror/regression and preflight tests all pass |

### Measured visual-quality evidence

`runs/m9_gen42/manifest.json`: 20 audited images, `classified_fatal_violations = 0`, `raw_box_segment_contacts = 0`, 198 authorized port contacts, all nine family quotas met. Rejections were 10 `family_quota_miss`, 2 `layout_infeasible`, 1 `near_duplicate`; all accepted diagrams used the `base` layout. Layout diagnostics recorded 5,569 candidate evaluations, 4 A* fallbacks, 968 A* expansions, 197 label retries, 6,537 routing work units, zero hard-conflict edges and zero label conflicts.

`tests/negative/test_visual_quality_mutations.py` mutates actual saved artifacts: deleted route, moved endpoint, missing glyph/box/port/junction/crossing marker, forged label text/position, moved label, changed edge style, removed crossing declaration and mismatched layout key. Each must be classified with its specific fatal code.

`docs/evidence/m3_42_quality_refined.json` and `m3_42_quality_regenerated.json` preserve the legacy-run audit: a direct saved-byte audit reports 958 parsing artifacts because that run predates structured `data-*` SVG metadata and is **inapplicable**; re-rendering its saved graphs with the current router and crossing reconciliation leaves 9 genuine route defects (6 `false_junction`, 3 `illegal_collinear_overlap`). Those are the defects the new hard gates reject.

### Multi-seed and holdout evidence

`docs/evidence/multiseed.json` records independent balanced runs; holdout seed 101 was selected from a deterministic candidate list and has zero semantic-hash overlap with seeds 42/43/44.

| Run | Attempts | Accepted | Quotas | Fatal visual | Topology classes | Class sizes | Hard-neg pairs | Shortcut flags | Saved verify |
|---|---:|---:|---:|---:|---:|---|---:|---|---|
| seed 42 | 31 | 18 | 9/9 | 0 | 12 | 4/3/2/1×9 | 28 | 0 | pass |
| seed 43 | 33 | 18 | 9/9 | 0 | 11 | 4/3/2/2/1×7 | 29 | 0 | pass |
| seed 44 | 26 | 18 | 9/9 | 0 | 11 | 4/2/2/2/2/1×6 | 23 | 0 | pass |
| holdout 101 | 17 | 12 | 9/9 | 0 | 9 | 3/2/1×7 | 11 | 0 | pass |

All 66 saved tasks passed the no-image shortcut screen. The holdout was reserved for reporting, not tuning. Preflight on the mock evaluation is `label: MOCK`, `worst_case_usd: 0.0`, `network_allowed: false`, `spend_allowed: false`, `ok: true`; a negative test proves a live adapter with an insufficient cap raises `budget_preflight_failed` before any request.

### Untested or unimplemented claims

1. No human visual sign-off was performed. The agent cannot view PNGs; `review-pack` is preparation evidence only. At least one image per pattern exists in `runs/m9_gen42/review_pack/contact_sheet.png`, but human inspection remains open (ADR-005/018).
2. No independent machine-vision proof of rendered geometry exists. SVG/PNG coordinate checks and structural classification are not human legibility judgement or OCR certification.
3. No live provider adapter, credentials, audited SDK or spend authorization exists. Mock accuracy 0.500 is fake deterministic scoring, not a frontier-model result.
4. Difficulty is an uncalibrated structural proxy, not measured human or model difficulty; passing the shortcut screen is necessary but not sufficient to prove visual necessity.
5. No ISO/ISA/DEXPI compliance, process-safety validation or industrial-deployment claim is made.

### Next highest risk

Human review of the contact sheet and independent machine-vision/geometry verification are the remaining acceptance gates. After that, a separately authorized, capped live evaluation could be attempted; none was performed here.

## Milestones M10-M14 — targeted visual repairs and partial final evidence (2026-11-24)

The owner requested an immediate GitHub push for manual review, so the full pytest run and the remaining CLI gate sequence were stopped rather than reported as passed. This section records only checks that actually completed. `VISUAL_AUTOMATED` remains `PENDING_FINAL_GATES`; no human, domain-expert, standards, live-model or spend claim is made.

### Implemented modules

- `src/pidfactory/render.py`, `layout/geometry.py`, `layout/quality.py`, `runverifier.py` — visible terminal attachment contract and saved-byte terminal gates.
- `src/pidfactory/layout/geometry.py`, `layout/routing.py`, `raster_audit.py`, `validate.py` — deterministic font metrics, owner-only label/route contacts, crossing occlusion rejection and final-resolution raster collision evidence.
- `src/pidfactory/layout/framing.py`, `pipeline.py`, `render.py`, `task_schema.py` — deterministic content-aware `viewBox` framing persisted in tasks, pairs, validators and overlays.
- `src/pidfactory/reviewpack.py`, `tasks.py`, `cli.py`, `report.py`, `scripts/multiseed_evidence.py` — exact Q/A exports, audit-only gallery and overlays, pair cards, exact graph diffs/hashes/viewBoxes, and shortcut screening over all scored tasks.
- `src/pidfactory/diversity.py`, `domain/grammar.py`, `domain/rewrites.py` — nonsequential tags, tag-regularity screening, structural distributions and layout-class counts.
- `tests/negative/test_visible_terminals.py`, `tests/negative/test_raster_collisions.py`, `tests/unit/test_framing.py`, plus expanded review-pack, diversity and family-quota tests.

### Commands actually completed or explicitly stopped

| Step | Command | Exit | Seconds | Status |
|---|---|---|---|---|
| sync_lint_types | uv sync --locked --dev; uv run ruff check .; uv run ruff format --check .; uv run mypy | 0 | 1.37 | COMPLETED |
| targeted_visual_tests | uv run pytest -q tests/unit/test_reviewpack.py | 0 | 1.88 | COMPLETED |
| targeted_m10_m14_suite | uv run pytest -q (visual/quota suite) | 0 | 871.05 | COMPLETED_BEFORE_FINAL_REVIEWPACK_FIX |
| full_pytest | uv run pytest -q | None | None | INTERRUPTED_BY_OWNER_REQUEST |
| doctor | uv run pidfactory doctor | 0 | 1.99 | COMPLETED |
| self-test | uv run pidfactory self-test | 0 | 3.99 | COMPLETED |
| offline_demo | uv run pidfactory demo --offline --seed 42 --out runs/demo_final | 0 | 105.59 | COMPLETED |
| generate_final | uv run pidfactory generate --seed 42 --count 18 --balance-families --out runs/m14_main42 | 0 | 65.65 | COMPLETED |
| validate_final | uv run pidfactory validate --run runs/m14_main42 | 0 | 52.53 | COMPLETED |
| analyze_diversity_final | uv run pidfactory analyze-diversity --run runs/m14_main42 | 0 | 1.79 | COMPLETED |
| review_pack_final | uv run pidfactory review-pack --run runs/m14_main42 | 0 | 17.66 | COMPLETED |
| screen_shortcuts_final | uv run pidfactory screen-shortcuts --run runs/m14_main42 | 0 | 1.8 | COMPLETED |

The full `uv run pytest -q` job and the CLI gate runner were interrupted by the owner-requested push. Their earlier partial output is not presented as a completed pass. Replay comparison, multiseed/holdout, mock evaluation and final HTML report are therefore deferred.

### Final seed-42 generation and static gates

- `runs/m14_main42`: 18 accepted tasks in 48 attempts; 30 bounded rejections ({"family_quota_miss": 29, "layout_infeasible": 1}).
- Family quotas: 9/9 met, two tasks per family. Patterns: {"bypass": 1, "crossing": 6, "exchanger_bypass": 1, "measurement_control": 2, "split_merge": 5, "transfer": 3}. Complexity proxy: {"hard": 6, "moderate": 12}.
- Saved visual quality: {"authorized_port_contacts": 234, "classified_fatal_violations": 0, "fatal_counts_by_code": {}, "images": 25, "raw_box_segment_contacts": 0, "zero_fatal": true} across 25 images. Delivered pixel scale: x 1.534-1.914, y 1.534-1.914.
- Review-pack raster measurements: {"clipped_labels": 0, "images": 25, "labels_measured": 170, "low_contrast_labels": 0, "pair_question_records": 7, "question_records": 25}. A pair-variant label frame bug was fixed before the final pack, which now reports zero low-contrast and zero clipped labels.
- Pair contracts: 7 pairs ({"layout_invariant": 5, "topology_counterfactual": 2}), each with exact image refs, SVG/PNG hashes, shared viewBoxes, answer relation and edge-level graph diff.
- Validation report: {"details": {"generator_version": "0.1.0", "semantic_hash_manifest": "51a4824e18ff460f0a9aa66c1cb62a3d394032cf872c58924d179e2990fe1c6c", "semantic_hash_recomputed": "51a4824e18ff460f0a9aa66c1cb62a3d394032cf872c58924d179e2990fe1c6c"}, "failures": [], "ok": true, "pairs_checked": 7, "run_dir_name": "m14_main42", "tasks_checked": 18}.
- Shortcut screen over 25 scored tasks: `ok = true`, findings [].

### Diversity

- Tag-distinct graphs: 18; topology-distinct: 14; layout-distinct: 18; topology-and-layout-distinct: 18.
- Topology class sizes: [5, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]. Layout class sizes: [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1].
- Tag regularity: {"arithmetic_sequences": [], "limitation": "No arithmetic sequence is evidence that tag numbers cannot encode other nonvisual cues; this is a deterministic screen, not a VLM test.", "numeric_suffix_fraction": 0.898438, "tags_total": 128, "tags_with_numeric_suffix": 115}.
- Structural distributions: {"branch_node_count_histogram": {"0": 6, "1": 12}, "cycle_node_count_histogram": {"0": 18}, "declared_crossing_count_histogram": {"0": 17, "1": 1}, "degree_histogram": {"1": 44, "2": 64, "3": 20}, "limitation": "Typed graph proxies only; path depth is undefined for cyclic projections and is not calibrated to VLM difficulty.", "longest_path_depth_histogram": {"3": 2, "4": 11, "5": 2, "6": 2, "7": 1}}.
- Layout signature method: 20px-quantized layout_hints plus layout_key; visual arrangement proxy, not an isomorphism proof or a VLM-difficulty measurement.

### Refreshed visual review bundle

`docs/evidence/visual_repair_bundle/` contains 25 exact Q/A rows, 25 refreshed model-facing PNGs, 8 before/after comparison sheets, 7 audit-only pair cards, the full review pack, contact sheets, source-review material and a blinded answer-withheld package. `EVIDENCE_MANIFEST.json` records the partial gate status, command outcomes, statuses and key artifact hashes.

Original-review comparisons use representative refreshed diagrams with different IDs; they are not seed replays. The original AI review remains `COMPLETED_WITH_BLOCKERS` and is not sign-off for the refreshed output.

### Status and untested claims

| Status | Value |
|---|---|
| VISUAL_AUTOMATED | PENDING_FINAL_GATES |
| AI_VISUAL_REVIEW | COMPLETED_WITH_BLOCKERS |
| HUMAN_SIGNOFF | PENDING |
| DOMAIN_EXPERT_SIGNOFF | PENDING |
| LIVE_VLM_EVALUATION | NOT_STARTED |
| BLIND_IMAGE_ONLY_REVIEW | BLOCKED_NO_IMAGE_CAPABLE_REVIEWER |

1. Full pytest, replay comparison, multiseed/holdout, mock evaluation and final report generation were not completed for this final source state; they are deferred by owner instruction.
2. No human visual sign-off was performed. Neither the current agent nor a separate subagent could ingest PNG pixels; the blind image-only review is blocked and no disagreement rate is claimed.
3. No post-repair visual inspection of every supported pattern was performed. Owner manual review is pending.
4. No independent machine-vision proof of rendered geometry exists. SVG structure, structural probes and raster masks are not human legibility judgement.
5. No live model call, audited provider adapter, credentials or spend authorization exists. No final mock metrics are claimed in this pass.
6. Difficulty, layout classes and tag regularity are uncalibrated structural proxies, not VLM-difficulty measurements.
7. No ISO, ISA, PIP or DEXPI conformity, process-safety validation or industrial-deployment claim is made. The double-bar boundary symbol is a project-defined convention only.

### Next highest risk

Owner manual inspection of `docs/evidence/visual_repair_bundle/AI_VISUAL_REVIEW_REQUEST.md` and the refreshed images, followed later by completion of the deferred automated gates and, only with separate authorization, a capped live evaluation.

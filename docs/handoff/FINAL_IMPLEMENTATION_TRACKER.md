# Final implementation tracker

## Evaluation transition update — 2026-12-03

- [x] Kept `codex/industrial-cad-final-sprint` as the working branch; no
  commit or push was made.
- [x] Froze a 64-request foundational primary package with 8 task records in
  each of 8 capability labels (48 development, 16 holdout), one unique image
  per request, private answers outside the model package, and a verified
  answer-free ZIP. Request SHA-256:
  `84dbe6812c474efb5d4578a084b5453555df791e428b2a76eecf23e8e45d954d`.
- [x] Added a deterministic industrial-CAD redraft control pool. It accepted
  11 of 16 appearance-redraft candidates (68.75%) and rejected five for
  saved-image issues; these are paired renderings of existing graph instances,
  not new topology examples.
- [x] Added a supplementary one-image industrial CAD request and a
  three-band component-count contact sheet. The bands are descriptive
  construction complexity, not calibrated model difficulty.
- [x] Added a response importer with package/request/image fingerprint checks,
  exact raw-response retention, and separate strict/semantic scores. A
  synthetic 64-response contract smoke passed; it is explicitly not model
  evidence.
- [x] Completed genuine Qwen3-VL-2B-Instruct inference on authorized Colab
  CPU with pinned revision and incremental fsync: 64/64 responses, all
  `status=ok`, no missing or infrastructure failures. The client disconnected
  after 63 rows; the runner resumed after validating fingerprints and completed
  the last request.
- [x] Downloaded raw responses and runtime metadata and scored the complete
  frozen primary package: 40/64 strict and semantic correct (62.5%); response
  schema compliance 58/64 (90.6%). The holdout score is 13/16, but the holdout
  is small, development-derived, and has known topology overlap. Results and
  detailed limitations are in
  `docs/evidence/final_evaluation_v1/qwen3vl2b_primary64_results.md`.
- [x] Corrected the Kaggle availability audit: the authenticated CLI uses the
  existing `~/.kaggle/credentials.json` file and is invoked through `uvx`.
  Uploaded the allowlisted answer-free package as a private Kaggle dataset and
  ran InternVL3.5-8B on the same 64 requests using two Tesla T4 GPUs. All 64
  responses succeeded; strict accuracy was 43/64 and semantic accuracy 47/64.
  The paired comparison is in
  `docs/evidence/final_evaluation_v1/multi_model_primary64_comparison.md`.
- [x] Stopped the idle Colab CPU session after Kaggle GPU execution completed.
- [x] Completed same-package SmolVLM2-2.2B inference on authorized Kaggle
  GPUs; all 64 requests returned successfully, with semantic score 27/64
  (42.2%). Three models now share one frozen request/image package. The result
  is descriptive because the source set is small and development-derived.
- [ ] Execute new-set evaluation on the advanced diagnostic package and the
  CAD appearance controls where resources permit.

Local verification for the newly added evaluation scripts: Ruff format check,
Ruff lint, mypy on the eight scripts, and `git diff --check` pass. No full
repository suite was rerun as part of this evaluation-only transition.

Status snapshot: 2026-12-03. This checklist records acceptance evidence, not a
claim that the repository is release-ready. Use `git log` for the commit that
contains each completed change. Historical evaluation outputs remain immutable.

Current source checkpoint: `f747ac223a78a5673c54c23ba643adf1051432a1` (port-aware industrial regional generator).
The previous GitHub Actions quality run [47090744562](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/47090744562)
passed on its earlier `14e4729` checkpoint. The current local full suite passed
375 tests in 386.80s; remote CI for `f0d4c3e` is pending. Three fresh M1 diagrams
are saved and pass persisted-artifact validation. They are oracle-grounded
examples, not new model evaluations.

## Phase 0 — Repository health

- [x] Reproduced the repository-wide formatter failure: 49 files needed formatting.
- [x] Formatted maintained Python and notebook code; formatting check reports
  279 files already formatted.
- [x] Fixed notebook lint issues and moved the Kaggle notebook's future import
  to a valid position. Ruff passes repository-wide.
- [x] Mypy passes for all 55 source modules.
- [x] Local fast regression tier: 325 passed, 34 deselected in 107.66 seconds
  (OpenCV was installed locally).
- [x] Remote fast regression tier: 323 passed, 1 skipped, 34 deselected in
  29.08 seconds. The skipped raster module requires the optional `raster` extra.
- [x] Full local release suite: 359 passed in 413.43 seconds. Slowest tests
  were balanced generation (136.22 seconds) and pair scoring (108.96 seconds).
- [x] Offline CLI integration: `tests/integration/test_cli.py::test_demo_is_offline_and_complete`
  passed locally and remotely (1 test; 3.53 seconds in CI).
- [x] `uv build` created source and wheel distributions.
- [x] GitHub Actions passed on `fa26c3e4d518322f6ec5c05384d2b7a18e7965d1`:
  formatting, Ruff, mypy, fast tests, offline integration and package build
  (run [46972754841](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46972754841)).
- [x] GitHub Actions passed on `eee422796aec31f3717ec87e6e18304664648f92`
  (run [46977573399](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46977573399)).
- [x] GitHub Actions passed on `e67f8d11cbd48d4da0b5fbad70fda6a1a11c6030`
  (run [46984868875](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46984868875)).
- [x] Current working-tree changes pass the full local suite: 361 passed in
  368.83s, including the formerly slow family-quota test (121.64s), at code
  commit `cfe2b085bb9ce1487e773fe9a76b4113687846fe` plus evidence/documentation
  changes. Shortcut-screen pair-contract changes passed 20 focused tests in
  224.26s and remote CI on `4067931af3e173237cd9b703d57c21d22c8a9a4f`
  (run [46986001151](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46986001151)).
  The subsequent exact-question score correction passed 15 focused tests in
  103.02s; GitHub Actions passed for `17b32813c1ddd90bac6e0bf34a41d40154ad7738`
  (run [46987362653](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46987362653)).
- [x] GitHub Actions passed for the archived pilot at
  `aec7f94e759d668b74d554f56cf02de896e77f07`
  (run [46987598848](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46987598848)).
- [x] `pidfactory doctor` reports offline suitability PASS; `pidfactory self-test`
  passes the six built-in patterns.
- [x] Reproduced and profiled the balanced family-quota integration test; it
  passes in 135.28 seconds alone and 136.22 seconds in the full suite. Stack
  samples identified A* segment-contact checks and per-label CairoSVG
  rasterization as hotspots. A* now reuses contact classifications, filters
  distant segments by expanded bounds, and the raster audit renders all labels
  in one pass. The full test still takes over two minutes.
- [ ] Run saved-artifact validation and clean-environment studio checks.

## Phase 1 — Graph and oracle correctness

- [x] Excluded source, destination and intermediate nodes are rejected by route
  enumeration and reachability.
- [x] A zero-length route requires an existing, permitted node.
- [x] Bounded enumeration reports completeness and termination reason; explicit
  truncation in the compatibility API raises instead of returning a misleading
  exact-looking list.
- [x] Regression coverage exercises 128 directed routes, exact-limit completion,
  overflow and simple-path behavior on cyclic graphs.
- [x] The shuffled-package unit test now uses a synthetic temporary owner map;
  CI does not require the private answer-key file.
- [x] Versioned `route_instrument_control_valve_v2` derives its vessel from the
  constrained routes and rejects hidden `vessel_id` arguments or ambiguous
  vessel selections; v1 remains registered for historical tasks.
- [ ] Audit every registered oracle operation's argument types, supported graph
  class, tie rules, empty-result behavior and independent cross-check.
- [ ] Add exact DAG route-count dynamic programming where route-count callers
  need counts beyond their declared enumeration limits.

## Phase 2 — Scientific validity and shortcuts

- [x] Instrumentation acceptance no longer requires the middle valve to be the
  answer. Typed evidence IDs include the oracle's measurement and signal chain.
- [x] New instrumentation question wording uses route conditions to select the
  vessel and does not name that vessel in the question.
- [x] Generator contract checks route-selected-vessel uniqueness, process-only
  ambiguity and a complete typed instrument chain.
- [x] Removed the constructor's forced middle-valve target. Over 256 independent
  seeds, the 3-valve position counts were 101/79/86 and 4-valve counts were
  70/61/51/64.
- [x] Regenerated source-locked evidence in
  `docs/evidence/instrument_signal_families_v4/` from source commit
  `cfe2b085bb9ce1487e773fe9a76b4113687846fe`: 4 validated families, 12 states
  and 2 topology classes. All family states have identical label geometry;
  SVG/PNG changes are confined to the intended signal paths. This verifier uses
  typed SVG reconstruction plus SVG-guided raster corroboration, not independent
  PNG typed-edge reconstruction.
- [x] First/middle/last baselines each score 4/12; nearest valve scores 4/12;
  vessel-suffix-plus-one scores 0/12. Process-only outputs are ambiguous in all
  12 states. These are executable heuristics, not model results.
- [x] Shortcut-screen v2 reports exact-question-only accuracy and audits that
  layout-invariant/topology-counterfactual pairs preserve identical wording;
  layout-invariant pairs must preserve the reference answer. Integrated into
  the existing CLI, family-quota acceptance check and report pipeline.
- [x] A fresh diagnostic pilot at
  `docs/evidence/research_v4_capability_pilot_20261203/` contains 12 tasks over
  constrained reachability, crossing/junction discrimination, instrument
  tracing and multi-hop reasoning. The saved-artifact validator passed all 12
  tasks and 5 pair variants. Diversity analysis found 10 typed topology classes.
  Shortcut screen had no flags, but the run has no answer-changing pairs and is
  not the final benchmark.
- [x] The previous `capability_image_showcase_verified_20261201` run was
  rechecked with the current saved-byte validator and failed on geometry,
  crossing declarations and raster labels. It is historical evidence only and
  is excluded from the new pilot.
- [x] Fixed marker-normalization idempotence; focused marker/rewrite/family-quota
  suite passed 20 tests in 132.32s, and CI passed on
  `e9c6c8f7616a4e9d6d5a4243b9d0a3613acf9a20`
  (run [46989936831](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/46989936831)).
- [x] Replayed the same-seed 96-task balanced common generation after the fix.
  The source-locked evidence in
  `docs/evidence/research_v4_common_development_20261203/` contains 96 tasks in
  9 operation families, 96 graph-hash groups, 45 typed topology classes and 5
  answer-preserving layout variants. Saved-byte validation passed all 96 tasks
  and pair variants. The shortcut screen reported no flags; its repeated exact
  question groups cover 19/101 records and include 2 groups with differing
  answers. A graph-hash-grouped development/holdout split and 411-file SHA-256
  inventory are included.
- [x] Prepared a blinded answer-first package of 101 items at
  `docs/evidence/human_review_common_development_v1/`; answer mapping is in
  ignored local `runs/research_v4_common_development_owner_mapping.private.json`.
  Independent responses have not been collected.
- [ ] This is a frozen development dataset, not the final research benchmark:
  answer-changing intervention families, certified answerability, model runs,
  independent human responses and a broader shortcut audit remain outstanding.
- [ ] Integrate text, visual and packaging shortcut baselines into dataset
  acceptance, including held-out family splits.
- [ ] Add positive/negative matched families for crossings, signal assignment,
  missing evidence and answer-preserving changes.

### Follow-up verification probe

- [x] Lowered the SVG label-recognition floor from 15 to 12 logical units so
  the default 14-unit diagnostic renderer is considered by the independent SVG
  reconstructor. Added a regression using a saved-style 14-unit transfer graph;
  the reconstructed typed graph matches.
- [x] Probed all 21 `instrument`/`control` task records in the archived 96-task
  development dataset. Exact typed SVG reconstruction succeeded on 10/21;
  the other 11 remain incomplete because of arrow-association or label
  ambiguity. This is a parser-coverage probe, not a PNG reconstruction result
  or an independent-sample performance estimate. Reproduce by loading each
  task's saved graph/SVG and calling `audit_svg_typed_graph`.
- [ ] Extend the parser for the remaining supported diagram states, expose
  supported/unsupported coverage through the standard saved-artifact
  validation pipeline, and continue pixel-only PNG reconstruction separately.
- [x] Audited all 96 saved SVGs with the SVG-only typed relationship parser.
  Exact reconstruction succeeded for 61/96 records (63.5%); instrument/control
  records were exact on 10/21. The other records are explicitly partial or
  unsupported. Arrow-to-line association is the most frequent parser issue.
  Per-task missing/extra relationships and parser issues are in
  `docs/evidence/research_v4_svg_reconstruction_audit_v1/`. This compares
  reconstructed relationships with the graph only after parsing; it does not
  recompute answers or parse PNG pixels.
- [x] Inspected the 11 incomplete instrument/control records individually.
  Ten were caused by rendered process lines with no visible arrowhead on short
  inline-equipment spans; the remaining case also has ambiguous label-to-symbol
  association and unresolved endpoints. Updated `render.py` to scale arrowheads
  to short spans and rerendered the 11 records. The SVG-only parser now exactly
  reconstructs 10/11 fresh renders; the remaining multi-stage case stays
  unsupported due to label ambiguity. Evidence and saved PNG/SVG artifacts are
  in `docs/evidence/svg_compact_arrow_repair_probe_v1/`. Historical source PNGs
  and the 61/96 audit are unchanged.
- [x] Added a compact-instrumentation regression requiring one visible arrow per
  process edge and no arrow-association parser issue. Focused renderer,
  reconstruction and heterogeneous-instrumentation tests passed 22 tests;
  Ruff and mypy passed after this fix. Remote CI for the immediately preceding
  evidence commit passed (run [47087759068](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/47087759068));
  the renderer follow-up CI also passed on `d18f580` (run
  [47088864173](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/47088864173)).
- [x] Full regression suite after the renderer change: 365 passed in 393.98s.
  The slowest tests were balanced family generation (127.73s) and pair scoring
  (105.54s); neither was interrupted.

## Advanced diagnostic candidate

- [x] Assembled `docs/evidence/advanced_diagnostic_v1/` from existing validated
  archives without modifying the foundational 96-task dataset. It contains 63
  answer-free image requests: 32 direction states (16 matched pairs), 12
  instrument-signal states, 12 capability-pilot tasks, four questions on one
  24-equipment graph, and three masked answerability cases.
- [x] Recomputed current graph validation and oracle results for all 60
  graph-backed records; checked the three finite masked-evidence certificates;
  decoded and fingerprinted all images; and rechecked typed SVG reconstruction
  where the source operation supports it.
- [x] Kept related intervention and typed-isomorphic groups together. The
  graph-backed portion has 53 typed topology classes, with 38 development and
  15 holdout classes and no overlap. The three masked cases and the single
  witness graph remain development-only, so the suite has no answerability
  holdout and limited independent coverage for multi-constraint route tasks.
- [x] Verified the public request allowlist contains no answers or source/family
  state labels; the private answer mapping remains ignored under `runs/`.
  Reassembled into a temporary directory and verified every package checksum;
  the 63-task count and 47/16 split reproduced.
- [ ] This is a development candidate assembled from archives with different
  source protocols, not a frozen final benchmark. It has not been model-run or
  independently human-reviewed. Its small capability strata do not support
  broad generalization claims.
- [ ] The complete 96-task evaluation package and the 63-task advanced package
  still need execution adapters and genuine model responses under a common
  protocol. No new model inference is claimed.

## Industrial dense generator — M1

- [x] Added the versioned `industrial_dense_v1` profile to the standard CLI.
  It composes separation, heat-exchange, parallel-pump and instrumentation
  regions; the current accepted network has 24 components, 32 connections,
  four junctions, three instrument chains and two pump trains.
- [x] Added schema-v2 port offsets, component dimensions/orientation and
  explicit internal transitions. Port-aware process traversal preserves
  independent exchanger circuits; a regression demonstrates that the legacy
  component-owner projection would incorrectly cross them.
- [x] Added reusable constructors for separation-column, vessel, heat-exchange
  bypass, parallel-pump and measurement/control modules. The renderer draws the
  multi-port column, separate exchanger circuit, process headers and distinct
  measurement/control line styles.
- [x] Added a route-plus-instrument question whose oracle derives the first
  vessel downstream of a required exchanger from complete port-level route
  enumeration. The oracle rejects a hidden `vessel_id`, requires an unambiguous
  selected vessel and traces the visible measurement/transmitter/controller/
  valve relationships. A signal-endpoint mutation changes the valve answer
  while leaving every process pipe unchanged.
- [x] Fresh standard CLI run at `docs/evidence/industrial_dense_v1_m1/` generated
  three saved PNG/SVG tasks in 17 attempts; all three pass saved-byte
  `pidfactory validate`. The questions return tag answers, not model responses.
- [x] Focused port graph, instrumentation, render-profile and canonical-config
  tests pass (27 passed); Ruff and mypy pass for the current source tree.
- [x] Full local regression suite passed after the regional profile and oracle
  changes: 375 passed in 386.80 seconds. Repository formatting and Ruff pass;
  mypy passes for 57 source files; `uv build` produced the sdist and wheel.
- [x] Standard saved-artifact validation passed on the three newly saved M1
  diagrams. This validates saved graph/SVG/PNG/task contracts; it is not
  independent pixel-only typed graph reconstruction.
- [ ] This is a supported M1 regional profile, not yet a broad industrial
  grammar. Three-train layout candidates are not accepted reliably; 14/17
  attempts in the recorded run failed layout feasibility. External utility
  connections, arbitrary module composition, compactness optimization,
  independent PNG port reconstruction and model evaluation remain open.

## Reference-guided industrial generation — first structural v2 probe

- [x] Added `docs/research/industrial_reference_profile.md` after inspecting
  the DEXPI reference XML/SVG and reviewing SynthPID, PID2Graph, pyDEXPI, ELK,
  and libavoid. The note distinguishes physical equipment from ports, piping
  nodes, junctions and instrumentation objects; no external code or drawing
  asset was imported.
- [x] Added `industrial_dense_v2`, preserving the frozen v1 two-pump,
  valved-bypass output contract. V2 varies a real module choice: two/three pump
  trains and open/valved exchanger bypass. The first saved probe contains four
  accepted PNG/SVG/graph examples and two exact typed topology classes.
- [x] Saved the initial actual-output contact sheet at
  `docs/evidence/industrial_capability_v2_gallery/contact_sheet.png`, with
  source images and graphs under `structural_v2/`. The first fixed-seed run
  accepted 4/6 requested tasks in 36 attempts (11.1% yield); three accepted
  graphs use an open bypass and one uses a valved bypass. All accepted image
  records report successful saved-artifact validation.
- [x] Stabilized the v2 sampler on the validated two-pump frontier and reran
  seed 620 from the current source. It accepted 3/3 tasks in 4 attempts (75%
  yield), with one layout rejection, two exact typed topology classes, and
  zero fatal saved-image findings. Independent `pidfactory validate` passed on
  `structural_v2_current/` (3 tasks, 0 pair variants). The small sample does
  not establish a general yield rate.
- [x] Added `contact_sheet_current.png` with three frozen v1 images beside the
  three current v2 images. The contact sheet is an artifact preview, not a
  claim of four independent industrial architecture families.
- [x] Diagnosed repeated M1 rejections as fixed signal-corridor contacts, not
  14 distinct graph defects. The regional router now treats unmarked proper
  intersections as hard constraints and searches the full bounded candidate
  lane set for control signals. Re-rendering the saved v1 diagram 6064 through
  this path passed the saved-SVG visual audit with zero fatal findings.
- [x] Full local test suite passed after the router and profile changes: 378
  tests in 394.10 seconds. After the final sampler clamp, focused industrial
  tests (19), formatting, Ruff, mypy, and `uv build` passed again.
- [ ] Three-pump layout remains unsupported: a direct saved-artifact probe
  found a signal route through a vessel and a pump-branch/header contact. It
  was rejected, not included in the accepted gallery. More routing work is
  needed before pump-count diversity can be claimed.
- [ ] The v2 probe has only two structural classes and one architecture family.
  Capability-conditioned witness generation, D1–D5 bands, balanced
  difficulty, multi-layer duplicate selection and the 15-image gallery remain
  unimplemented. The current contact sheet must not be presented as proof of
  broad architecture diversity.

## Remaining release phases

- [x] Add and expose a dense multi-train process-sheet pattern through the
  standard expanded grammar and CLI. The pattern builds nested exchanger/valve
  alternatives and three typed instrument loops from a semantic graph; a
  standard CLI run produced and saved 33 components, 48 typed connections,
  eight junctions and six process routes. `pidfactory validate` passed the
  persisted run at `docs/evidence/dense_process_sheet_cli_v1/`.
- [ ] Integrate the remaining research generation mechanisms into a unified
  profile, or freeze a clearly documented set of supported workflows.
- [ ] Reproduce outstanding rendering rejections and compact supported layouts.
- [ ] Run typed SVG reconstruction from the standard acceptance pipeline and
  establish honest pixel-only reconstruction coverage.
- [ ] Unify structured task, response, family scoring and answer-free export
  contracts without changing historical scores.
- [ ] Freeze a broad, diverse, shortcut-audited benchmark with family-separated
  development and holdout sets.
- [ ] Evaluate available models on the frozen benchmark; archive raw outputs and
  exact preprocessing. Compute access and authorized human review remain
  external dependencies when unavailable.
- [ ] Evaluate targeted diagnostic selection on held-out model responses.
- [x] Built an initial offline local evidence browser with actual advanced-candidate
  images/questions, answer reveal, intervention-family navigation, validation
  details, masked-certificate summaries and historical six-model aggregate
  results. Build with `uv run python scripts/build_research_studio.py` and serve
  `runs/research_studio_v1/` locally. Chromium headless smoke populated the task
  list, image, intervention controls and historical table. The output contains
  private answers and must remain local.
- [ ] The evidence browser is not the full requested studio: it does not run
  generation interactively, show executable alternative-strategy predictions,
  or replay per-request historical raw model outputs. The consolidated model
  report only provides aggregates; new candidate results are absent.
- [x] Update the active README and work plan to reflect the current main
  checkpoint, the validated development dataset, and the distinction between
  historical model results and new-set results. Historical M19 instructions
  remain preserved and clearly marked as superseded.
- [ ] Produce the consolidated research report from validated benchmark and
  model evidence.
- [ ] Complete security, licensing, reproducibility and final release checks.

## Current external constraints

- Last checked Colab balance: 0 compute units and 0 active assignments.
- Kaggle CLI and local NVIDIA GPU were unavailable in the checked environment.
- The blinded human review package is prepared, but independent responses are
  not present.
- The advanced candidate has an answer-free package, but no new inference was
  run. The last Colab check found 0.00 compute units and no active assignments;
  Kaggle CLI and a local NVIDIA GPU were unavailable.
- No new model inference is claimed by this tracker.

## Reference-guided CAD sprint (working tree after de7a1b4)

- [x] Added the optional `industrial_cad` drafting profile with revised
  column, vessel, exchanger, pump, and control-valve glyphs. Existing
  `benchmark_clean` output remains the historical profile.
- [x] Added pump-module suction/discharge isolation as a new process topology
  choice and versioned it as `industrial_dense_v3`. `industrial_dense_v2` was
  restored to its original behavior after a replay check found accidental
  seed drift. The v2 current-source run subsequently validated (3 tasks, 0
  pairs).
- [x] Generated one full v3 image/question/answer package at seed 620, attempt
  0. It contains 24 components and 32 connections; the answer is independently
  recomputed, and graph/oracle/geometry/image/visual-quality/raster checks all
  passed. This is a single validated candidate, not a batch-yield estimate.
- [x] Redrafted three saved industrial v2 graphs and one existing 33-component
  dense-process-sheet graph. Saved route/anchor, visual-quality and raster
  checks passed for the redrafted images. Before/after and symbol sheets are
  archived under `docs/evidence/industrial_capability_v2_gallery/`.
- [x] Created `docs/research/industrial_cad_sprint.md` with actual image links,
  reproduction commands and limitations.
- [ ] Four process architecture families, parametric module composition,
  capability-conditioned difficulty, broad generation statistics and D1-D5
  gallery are still not implemented. The current industrial profile is still
  mostly fixed regional geometry.
- [ ] Standard CLI matched-pair generation for the new v3 candidate was not
  accepted in the one-task probe (`pair_visual_quality`). The standalone
  validated example script demonstrates a candidate but does not establish
  reliable batch generation.
- [ ] No new model inference or human review was performed.
- [x] Final local checks on this working tree: `uv run ruff format --check .`,
  `uv run ruff check .`, `uv run mypy src`, `uv build`, and `uv run pytest -q`
  passed. The full suite reported 380 passed in 434.36 seconds; focused tests
  for the new profile/topology/configuration reported 20 passed in 1.79
  seconds.
- [x] A fixed five-seed, attempt-zero generation probe (seeds 620–624)
  accepted 1/5 candidates. Seeds 621–623 failed the visual gate for
  `false_junction`; seed 624 failed for `unrelated_edge_contact`. This is a
  small exploratory probe, not a general yield estimate.

## Reduced parallel-lane coupling (local working tree)

- [x] Added `industrial_region_network_v4`, which allocates process branches
  independently from instrument-chain count. Multiple instrument chains can
  occupy one longer process train, and regional stages can be serial transfers
  rather than requiring another complete fan-out/fan-in lane.
- [x] Preserved the exact component budgets while generating 16 saved PNG/SVG
  examples at 25, 50, 100 and 150 semantic components in
  `docs/evidence/industrial_region_network_gallery_v10/`. The answer-free
  package contains 16 requests; answers remain in the private mapping.
- [x] All accepted artifacts passed graph, oracle, geometry, image, raster and
  visual-quality gates. Saved PNG/SVG hashes match the manifest. The fixed
  gallery used 17 attempts, accepted 16 (94.12%), and took 125.29 seconds;
  one candidate was rejected for `wrong_attachment_or_port_side`.
- [x] Added regression coverage that higher instrument density does not force
  one process lane per chain. The focused suite reported 21 passed; Ruff and
  mypy passed for the changed implementation files.
- [ ] This reduces repeated lanes but does not yet produce reference-level
  industrial composition. The generated images still use a staged serpentine
  skeleton with long serial equipment trains. The four architecture labels
  still have only four process-only topology classes per scale in this gallery.
  Multi-source/multi-product process graphs, explicit functional module
  composition, and more varied region layout remain open; component count and
  route count must not be presented as a substitute for those properties.

## PID2Graph-seeded redraw bridge (local working tree)

- [x] Added `pidfactory.domain.pid2graph_seed` to read PID2Graph GraphML
  annotation graphs, validate bounding boxes, retain source hashes, and record
  the undirected annotation semantics. Connector and arrow chains are
  contracted, crossings are barriers, and edge class is assigned by majority
  along each contracted path. No process direction is inferred.
- [x] Added an original SVG redraw path that keeps the seed's object positions
  with deterministic small jitter, routes from seed connector waypoints, draws
  supported classes using PIDFactory glyphs, and assigns neutral tags. The
  answer-free count request is separated from the private key and graph.
- [x] Generated three full-resolution PNG/SVG redraws, per-image requests,
  keys, provenance and a contact sheet under
  `docs/evidence/pid2graph_seed_redraw_v1/`. The sources contain 437/433,
  320/308 and 280/279 annotation nodes/edges. The collapsed redraws contain
  102/52, 41/15 and 73/46 physical objects/links, plus 35, 59 and 15 arrow
  markers. Questions are visible-symbol counts; no model inference was run.
- [x] Added source attribution and CC BY-SA 4.0 terms for this evidence folder.
  This folder's licensing does not alter the repository's root license.
- [x] Focused tests: 6 passed. Ruff and mypy passed for the new module and
  script. This bridge is separate from the legacy process `DiagramGraph` and
  its port-aware route oracle.
- [x] Replayed all three diagrams from the checked-in GraphML seeds into
  `/tmp`; each PNG and SVG SHA-256 exactly matched the archived output.
- [ ] The redraw is an initial seed-based path, not yet synthesis of new
  process semantics. PID2Graph does not supply port roles, independent circuit
  transitions, or directed flow. Most routes follow seed connector geometry;
  direct object links use a simple Manhattan bend. The redraw has no recovered
  source text, full line-type model, or independent pixel-to-graph verification.
  It is not yet an integrated process `DiagramGraph` and must not be used to
  claim route-reasoning coverage or general P&ID generation.


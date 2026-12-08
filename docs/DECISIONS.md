# Engineering decision record

## ADR-001 — User override on pyDEXPI licensing

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** `PROMPT.md`, `LIBRARIES.md`, `RESEARCH.md`, and `ROADMAP.md` avoid or defer pyDEXPI because upstream code is AGPL-3.0. The user explicitly instructed that licensing need not block the build and that pyDEXPI may be used if needed.
- **Decision:** pyDEXPI is permitted. It will be evaluated against the actual requirement rather than banned by default. If adopted, the exact version, obligations, and integration boundary must still be recorded in `docs/LICENSING.md` and `uv.lock`. If it does not improve determinism, validation independence, or DEXPI interop, the core implementation stays independent.
- **Consequence:** Earlier license-avoidance language is superseded by this explicit user decision. Safety, credential protection, truthful reporting, and offline determinism remain non-negotiable.

## ADR-002 — Repository visibility and remote workflow

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The user requested a GitHub repository for company-oriented work and asked for pushes after each verified milestone.
- **Decision:** Create a private GitHub repository by default. Use `gh` for remote creation and `git` for commits/pushes. Each verified milestone gets a conventional commit and a push. No credentials, `.env` files, generated secrets, or proprietary customer data may be committed. Direct pushes to `main` are explicitly authorized by the owner, overriding the repository template's branch-only default.
- **Consequence:** The remote can be made public later by an explicit owner decision. The local `pyDEXPI_docs/` checkout is reference material and stays untracked/ignored.

## ADR-003 — Company-grade baseline

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The initial specifications emphasized a bounded prototype; the project adopts a durable product and research engineering baseline.
- **Decision:** Preserve the specs' P0/P1 technical gates because they protect validity and reproducibility. Raise engineering baseline with lockfile, CI, static checks, typed boundaries, security scanning, negative tests, documented evidence, and honest scope. Do not claim industrial certification or model results that were not actually produced.
- **Consequence:** Extra polish is acceptable only after the offline factory, validators, negative fixtures, and paired tests are green.

## ADR-004 — Offline mock evaluation only in this build

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The evaluation spec allows optional paid provider adapters, but no provider SDK has been audited in this workspace and no user consent for network/spend was given.
- **Decision:** Bundle a deterministic mock adapter that exercises every scoring branch. Keep live evaluation behind `--allow-network`, `--allow-spend` and a positive `--max-usd`; with those flags, the current adapter must still refuse before sending any request. Label every mock artifact `MOCK` and state that zero real models were evaluated.
- **Consequence:** No fabricated model scores, API costs, or provider results can enter reports. Paid evaluation remains explicitly unimplemented.

## ADR-005 — Human visual sign-off remains external

- **Date:** 2026-11-23
- **Status:** Open
- **Context:** Automated SVG/raster checks and a per-pattern contact sheet were produced, but the coding agent's image-reading tool reported no image-input support.
- **Decision:** Do not claim visual legibility certification from OCR or geometry checks alone. Publish the contact sheet and record human visual audit as an outstanding acceptance item.
- **Consequence:** The factory is useful and internally validated, but image readability and domain plausibility require a human reviewer before any external benchmark claim.

## ADR-006 — Validate persisted bytes, never regenerated substitutes

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The original `validate` command regenerated artifacts from saved graphs and compared them. That cannot detect a saved image that differs from its declared hash, a corrupted paired variant, a path-traversal `image_ref`, or inconsistent pair metadata; it also overwrote a report file inside the submitted run.
- **Decision:** `verify_run` inspects the actual saved manifest, tasks, graphs, SVG, PNG and pair files first, with containment/symlink checks, SHA-256 provenance checks, stable SVG `data-*` IDs, endpoint-anchor checks, independent oracle recomputation, and pair-consistency checks. Regeneration is only a secondary cross-check after saved bytes pass. Validation writes a separate `validation_report.json` but never modifies submitted evidence. All oracle programs are registered and fail closed.
- **Consequence:** Tampering is detected with named codes. A party able to rewrite every file including the manifest self-hash can still forge a self-consistent run; this layer is integrity QA, not cryptographic authorship.

## ADR-007 — Diversity must distinguish tags from topology

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The baseline reported "30 distinct graphs" using a tag-bearing semantic graph hash. Tag renaming alone created new hashes, so that number overstated structural variety and would support pseudoreplicated benchmark claims.
- **Decision:** Publish both `tag_distinct_graph_count` and `topology_distinct_graph_count`. The latter groups graphs by WL-4 bucketing and confirms each class with typed NetworkX `MultiDiGraph` isomorphism, ignoring tags/IDs/layout while preserving component types, junctions, port roles/mediums and edge kinds. The legacy `distinct_graphs` field remains only for backward compatibility.
- **Consequence:** The measured 30-task baseline is honestly reported as 30 tag-distinct but 6 topology-distinct graphs. Increasing structural variety requires real compositional rewrites, not renames.

## ADR-008 — Correct MultiDiGraph matching and topology semantics

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** NetworkX passes `edge_match` nested `{edge_key: attributes}` mappings for `MultiDiGraph`. The previous predicate called `.get("kind")` on that mapping, comparing `None` to `None`, so edge kinds and port roles were silently ignored. Junction endpoints also leaked raw junction IDs as role values. The undirected WL projection overwrote parallel-edge attributes, making the prefilter unsafe.
- **Decision:** `multi_edge_match` compares `Counter` multisets of full edge attribute tuples. Endpoint semantics use constant `junction` roles and declared mediums, never IDs. Component type, port interface, junction kind, edge kind, port roles/mediums, direction and parallel multiplicity are structural. Free-text `service` captions and layout are not. The WL prefilter encodes sorted parallel-edge kinds so isomorphic inputs always share a bucket. Per-class representative and member task IDs are saved in the manifest and `diversity.json`.
- **Consequence:** The corrected comparator keeps the measured 6 baseline classes for the six fixed motifs, but would now correctly separate graphs that differ only by edge kind, port roles, direction or parallel-edge multiset. Adversarial relabeling/reordering tests guard the invariant.

## ADR-009 — Bounded typed rewrite grammar with provenance

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** ADR-007 showed that the six hand-authored motifs gave only six topology classes at 30 tasks. Tag renaming cannot increase structural diversity, and unconstrained random graph mutation would produce invalid or physically absurd drawings.
- **Decision:** Keep the six reviewed motifs as the only seeds and apply at most three bounded, typed rewrites per graph (configurable 0-8, default 1-3, component cap 16). Five operators are allowed: inline isolation valve, measurement association, inline control valve, control-loop completion, and explicit valve bypass. Each operator declares domain preconditions and engineering assumptions, uses a deterministic substream keyed by `(seed, attempt, rewrite_index)`, records a hash-chained provenance entry with postcondition checks, and is rejected if unique IDs, endpoint validity or recomputed port occupancy fail. `attach_control_loop` is a dependency-closure rewrite attempted after a successful control-valve insertion. `--fixed-motifs` disables rewrites for exact baseline reproduction.
- **Consequence:** Measured seed-42 30-task run: 30 tag-distinct and 16 topology-distinct graphs, five operators all exercised, bounded rejection reasons recorded. Saved-run verification now recomputes declared counts/diversity and checks rewrite records against graph metadata. These are *drawing* productions, not process-engineering legality claims; no plant state or tuning is inferred.

## ADR-010 — Layout metadata reconciled before question generation

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** A typed rewrite can add or remove process line intersections. Seed motifs declare `crossing_ids` as layout hints, so a valid rewritten graph was rejected when the drawing had a different number of crossings (`junction_not_rendered` / `unintended_junction`). Marker ids are referenced by crossing questions, so they cannot be changed after a question is chosen.
- **Decision:** `prepare_graph_geometry()` runs once before question generation. It records the initial declaration count as stable `intended_crossing_count`, builds a geometry probe, and rewrites `crossing_ids` to exactly the crossings the layout draws. Extra crossings get coordinate-derived ids; stale declarations are dropped only before any question can reference them. The semantic graph hash is unchanged. Routing uses `intended_crossing_count` (not the mutable declaration) so probing and final rendering are deterministic and identical. Saved-run verification now checks declared crossings against rendered geometry with code `crossing_declaration_mismatch`.
- **Consequence:** At seed 42, attempts for 30 accepted tasks fell from 34 to 31 and topology classes rose from 16 to 18. Crossing questions still reference markers that exist in the final drawing. This is layout metadata repair, not an oracle change: the legend defines X markers as non-connected crossings.

## ADR-011 — Topology-aware placement and obstacle-aware routing

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** Rewritten components were placed from mid-point hints without collision checks, and pipes used a fixed midpoint L-route. Across a 30-task run this produced 10 component-box overlaps and 52 segment-through-box intersections, which hurts visual legibility even when validators pass.
- **Decision:** `plan_boxes()` places high process-degree hubs first, keeps reviewed hint positions where possible, and searches a bounded deterministic offset ladder for a collision-free lane (junction hints are obstacles). Routing generates up to 41 deterministic orthogonal alternatives per edge and ranks them by component-interior hits, crossing preservation, length and bend count. Custom waypoints remain authoritative for seed motifs.
- **Consequence:** On the same seed-42 run, component overlaps fell from 10 to 0, segment-through-box intersections from 52 to 15, and rendered non-junction crossings from 2 to 5. Remaining intersections occur on a few seed-motif waypoints and dense rewritten bypass lanes; they are documented visual-review items, not correctness failures.

## ADR-012 — Equal family quotas and first-class pair scoring

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** M2 produced only 1 bypass, 1 instrument and 2 control questions in a 30-task seed-42 run, making per-family accuracy unstable. Pair variants were validated and saved but never scored, so the "layout preserves the answer / topology changes the answer" contract was asserted in metadata only.
- **Decision:** `balance_families` (CLI `--balance-families`, default off to preserve earlier deterministic runs) schedules an equal integer target per enabled family: the largest-deficit family is passed as `preferred_family` to the oracle, and an off-quota result is retried up to five times only when the preferred family still has a deficit and the produced family is already at or above target. The oracle never invents an inapplicable question — it falls back to deterministic rotated order. Manifest records `family_quota` targets/achieved/met, and saved-run verification recomputes all three. Evaluation now scores both members of every saved pair: the base response is reused from the main evaluation, the variant is scored once, and per-pair results report `expected_relation` (equal for `layout_invariant`, different for `topology_counterfactual`), `predicted_relation`, `both_correct`, `relation_correct` and strict `pair_correct`.
- **Consequence:** At seed 42 all 9 families met their equal target (4/4/4/3/3/3/3/3/3) with 3 bounded `family_quota_miss` rejections, 30 accepted in 34 attempts, and 18 topology classes. Pair scoring is mock-only (2 pairs, relation accuracy 1.0, strict pair accuracy 0.5, USD 0.00). Quotas change task content and therefore canonical hashes; existing runs remain reproducible with the default (unbalanced) setting.

## ADR-013 — Report discloses quotas, pair contracts and untested claims

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** Earlier reports showed aggregate mock accuracy but hid family coverage, pair consistency and the boundary between verified and unverified claims. That invites over-reading of benchmark results.
- **Decision:** `report/index.html` now displays saved-run validation status, typed-topology diversity, a per-family target/achieved table, per-pair expected-vs-predicted relation results, and an explicit *Untested / unimplemented claims* block. `summary.json` carries `family_quota`, `pair_metrics`, `saved_run_validation_ok` and `untested_or_unimplemented_claims`.
- **Consequence:** The four standing gaps (no human visual sign-off, no live model call, no independent machine-vision geometry proof, no standards/compliance/deployment claim) are visible in every generated report rather than only in agent prose. Existing report consumers remain compatible because no prior key was removed.

## ADR-014 — Classified visual quality with fatal saved-byte gates

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** Raw geometry contacts conflated legitimate port touches and declared non-junction crossings with real defects. A previous saved-run audit reported 12 fatals that included crossing-ID mismatch false positives, while genuine route defects were not fatal at generation time.
- **Decision:** `layout/quality.py` emits typed `VisualViolation` records with severity, code, edge/component/label identifiers, coordinates and pixel details. It separates raw contacts/intersections from classified violations, exempts authorized port contacts and declared crossings that have a rendered neutral marker, and treats all other contacts as fatal. Crossing markers are matched to drawn crossings by position, not by ID, because `build_geometry()` remaps coordinate-derived IDs to stable graph declarations. Generation, `validate`, `verify_run`, `visual_quality.json` and the manifest all use the same classifier on the actual saved bytes. Twelve direct mutations (deleted route, shifted endpoint, missing glyph/box/port/junction/crossing marker, forged label text/position, moved label, changed edge style, removed crossing declaration, mismatched layout key) are covered by negative tests.
- **Consequence:** New runs must have `classified_fatal_violations == 0` or they are rejected. `runs/m3_42` predates structured SVG `data-*` metadata, so a saved-byte audit of that legacy run is inapplicable (958 parsing artifacts, not genuine visual defects); re-rendering its saved graphs with the current router and reconciled crossings leaves 9 real route defects, all of which the new hard gates reject. `docs/evidence/m3_42_quality_refined.json` and `m3_42_quality_regenerated.json` preserve both measurements. These are structural checks, not human legibility sign-off.

## ADR-015 — Bounded joint layout search with adaptive stubs

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** A fixed 26 px port stub overshot short port gaps (producing a backward collinear route) and punched into adjacent component boxes. Junction fan-out routes could reuse the same lane, and some graphs had no valid variant under the previously unconditional `LayoutError` path.
- **Decision:** Port stubs are now capped by endpoint separation and by free space along the outward ray before any component box or canvas edge. Candidate generation, hard-constraint checks, bounded A* fallback and label retries run for each of four deterministic layout keys; a graph with no zero-fatal variant is rejected as `layout_infeasible` with per-layout reasons. Accepted tasks persist `layout_diagnostics` (candidate evaluations, A* expansions, label retries, conflict lists), and the manifest aggregates routing work units plus the layout-key histogram. The quota miss streak limit was raised from 5 to 40 so a late deficit can still be filled within the bounded attempt budget.
- **Consequence:** Seed 42 with 18 balanced tasks now needs 31 attempts (was 43), accepts 18 tasks, meets all 9 family quotas and reports zero classified fatal violations. The 8-task report fixture also meets 9/9 quotas. Rejected attempts record concrete typed reasons instead of silently falling back to an unchecked layout.

## ADR-016 — Multi-seed evidence, holdout split and hard negatives

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** A single seed cannot distinguish genuine structural diversity from a lucky draw, and a count of topology classes gives no information about class imbalance or near-miss pairs.
- **Decision:** `scripts/multiseed_evidence.py` generates independent, balanced runs for seeds 42/43/44 plus a separate holdout seed (99) and records attempts, acceptance, quotas, visual quality, topology class sizes, hard-negative pairs, shortcut flags, saved-run verification and semantic-hash overlap. `diversity_summary()` now reports `hard_negative_pairs` and examples: graph pairs in *different* typed-isomorphism classes that share the same coarse `(components, junctions, connections)` signature. The holdout is reserved for reporting, not tuning; overlap with training semantic hashes must be empty.
- **Consequence:** Diversity claims are backed by measured distributions across seeds rather than one aggregate count. The measurements are saved in `docs/evidence/multiseed.json`; no result is interpreted as model performance.

## ADR-017 — Structural difficulty proxy and no-image shortcut screen

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The old `difficulty.layout_complexity = 1 or 2` made a mirrored drawing look harder without changing the reasoning problem — fake difficulty. Aggregate accuracy can also be inflated by answer leakage or a constant-answer baseline.
- **Decision:** Oracle difficulty factors are computed from semantic graph structure and question demands. `layout_complexity` is removed; `structural_complexity` derives from junction count and process out-degree and is invariant to layout key. Reports label these values a *structural difficulty proxy*, explicitly not calibrated human/model difficulty. `shortcuts.py` screens every saved task for answer tokens in question text, identifier leakage, absent visual-evidence declarations, and per-family majority baselines of at least 90% with five or more tasks. The CLI exposes `screen-shortcuts`; reports embed the flags and per-factor distributions.
- **Consequence:** Layout variants can no longer manufacture difficulty or uniqueness. Passing the screen is necessary but explicitly not sufficient evidence that vision is required; it is a cheap deterministic filter, not a human study.

## ADR-018 — Offline evaluation readiness and pending human review

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** The repository has a real scoring pipeline and a deterministic mock adapter, but no audited provider SDK, credentials, budget approval, or human visual sign-off. Publishing mock scores as model results would be false.
- **Decision:** `preflight_evaluation()` refuses any live run whose worst-case estimated spend exceeds the hard cap, before a request is attempted; the result is persisted as `preflight.json` and in `metrics.json`. Mock remains `MOCK`, USD 0.00, `real_models_evaluated = 0`. `review-pack` creates a deterministic Pillow contact sheet, per-image ink/label measurements and a `REVIEW.md` rubric headed **HUMAN_SIGNOFF: PENDING**. The generated pack deliberately cannot be edited into a sign-off claim.
- **Consequence:** The benchmark is evaluation-*ready* offline: tasks, oracle, scoring, cost guard and review material exist. Paid inference and human approval remain explicit external gates; no conclusion about frontier-model performance is asserted.

## ADR-019 — Layout-only pairs must preserve crossing evidence

- **Date:** 2026-11-23
- **Status:** Accepted
- **Context:** A mirrored variant could change which crossings are actually drawn. The saved graph then retained stale crossing declarations, and validation correctly rejected the pair. This is not a layout-only counterfactual because it changes the visual facts needed to answer the question.
- **Decision:** `make_layout_variant()` reconciles crossing declarations with the mirrored drawing before rendering. If the reconciliation status is not `unchanged`, or a referenced crossing marker no longer exists in either the crossing set or the junction set, the pair is skipped with a typed reason rather than emitted. A negative regression covers a seed-40 graph where the mirror adds a crossing.
- **Consequence:** Accepted layout pairs preserve the base task's answer under a purely visual transformation. The multiseed evidence script verifies every saved run, so any remaining cross-declaration drift fails generation evidence instead of being hidden in a report.

## ADR-020 — Marker questions declare marker-level visual evidence

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** The first shortcut screen run flagged 4/18 tasks per training seed with `missing_visual_evidence_declaration`. These were branch/crossing questions grounded in a junction or crossing marker, while `_image_regions()` only emitted boxes for component IDs. The screen was correctly detecting a real metadata gap, not a false positive.
- **Decision:** `_image_regions()` now emits a small pixel-scaled box around `junction_id`/`marker_id` points from the saved geometry in addition to component boxes. Semantic task hashing is unchanged because visual evidence is image-dependent metadata. A unit test builds a split/merge marker task and asserts that the region exists and that the shortcut screen passes.
- **Consequence:** Final multiseed evidence reports zero shortcut flags on all 54 training and 12 holdout tasks, while still preserving the negative detection test for genuinely missing declarations.

## ADR-021 - Visible terminal attachment is a saved-byte contract

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** The independent 20-image review found a repeated 64 px visual gap between inlet double-bar glyphs and the first process stroke. Logical ports and invisible boxes were correct, so graph and port-anchor checks could not detect the defect. The legend also did not explicitly define the double-bar convention.
- **Decision:** `_terminal_attachment()` derives the visible glyph placement from each terminal's declared process-side port. Inlet outer bars use the right edge and outlet outer bars use the left edge. Glyphs emit `data-terminal-anchor` / `data-terminal-side`; bars emit `data-role="terminal-bar"`, `data-id` and `data-terminal-kind`. The saved-SVG classifier now emits `visible_terminal_missing`, `visible_terminal_discontinuity` or `visible_terminal_extra_stub` for missing, moved or invented strokes, with an explicit `visible_terminal_contact` exemption for the authorized attachment point. The legend defines double bars as a project-owned off-page process boundary; no ISO/ISA/PIP/DEXPI conformity is claimed.
- **Consequence:** The four reproduced inlet examples and outlet/control examples now attach visible bars to the process stroke in generated artifacts. The final seed-42 run reports zero terminal fatals across 25 images. Negative tests move or remove a terminal bar while preserving the invisible port metadata and are rejected. This is structural evidence about the saved SVG, not human legibility sign-off.

## ADR-022 - Final-resolution text/route collision evidence

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** Dense rewritten measurement/control and crossing diagrams passed saved-SVG box checks while the review observed long tags crossing unrelated pipes. The previous width heuristic and routing objective did not treat actual glyph extents and non-owner pipes as a joint hard constraint.
- **Decision:** `layout/geometry.py` uses deterministic embedded DejaVu Sans Bold advance metrics for label widths. `layout/routing.py` scores nearby labels and crossings more strictly, explicitly rejects `crossing_occluded`, and keeps owner-only contacts as the sole label/route exception. `raster_audit.py` separately measures real-font text ink against route ink in the delivered 1600x1000 PNG using the same saved `viewBox`; generation, `validate` and `verify_run` share the typed result. Rejected layouts record `label_pair_overlap`, `label_pipe_occlusion` or `crossing_occluded`-style reasons rather than silently lowering the score.
- **Consequence:** Old sampled raster overlaps of 44 px and 20 px became 0 in structural probes; the final seed-42 run reports `classified_fatal_violations = 0` over 25 images. A local font-metric approximation and a raster mask are evidence, not an independent machine-vision proof or a human readability judgement. The original failing-before-fixing sequence used reproduction probes first and persisted tests afterward; that limitation is recorded rather than presented as strict TDD.

## ADR-023 - Dynamic framing with pair-shared viewBoxes

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** The reviewed images wasted substantial canvas around sparse diagrams, while naive cropping risked clipping labels and changing counterfactual framing. A percentage-sized background rectangle also produced false raster text/route hits once the `viewBox` moved.
- **Decision:** `layout/framing.py` computes a deterministic content frame from measured geometry, labels, legend and reserved margins. The exact `viewBox` is persisted in the SVG, task provenance, raster audit, validators and overlays, and is reused by both members of a pair. The model-facing background is painted over the exact frame, not a percentage rectangle tied to the old viewport.
- **Consequence:** Final delivered PNGs have measured scales of 1.534-1.914 SVG units per PNG pixel in x and y. The false background-induced raster collisions disappeared. Framing is a proxy for usable image area and is not proof of legibility after provider downscaling.

## ADR-024 - Inspectable, exact visual-review evidence

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** The original review had no question text, answer key, oracle arguments or graph diff beside the images, so image-to-answer correctness could not be checked. Pair cards also lacked exact before/after provenance.
- **Decision:** `reviewpack.py` writes an audit-only gallery, exact `audit_questions.json` / `audit_questions.csv` rows, evidence overlays, per-image pixel measurements and overlay hashes. Manifest pair records now carry base/variant image refs, PNG/SVG hashes, shared `viewBox`es and exact removed/added connections and node IDs. Visible tags use deterministic nonsequential suffixes and base numbers. `diversity.py` reports tag regularity, degree/path-depth/branch/cycle/crossing histograms and layout-class sizes with explicit limitations. Pair label measurements read either `diagrams/` or `pairs/` so mirrored variants use their saved frame.
- **Consequence:** The final seed-42 run exposes 25 exact Q/A rows (18 main, 7 scored pair variants), seven pair cards, and zero detected arithmetic tag sequences. A blind image-only package is provided without answers, but no reviewer in this environment had image input; the blind result and disagreement rate remain explicitly unavailable. Tag and layout regularity screens cannot prove the absence of text-only cues.

## ADR-025 - Screen the scored set and preserve family quotas

- **Date:** 2026-11-24
- **Status:** Accepted
- **Context:** `screen-shortcuts` flagged five main bypass answers all equal to `True`, although the scored set also contains bypass counterfactual variants with answer `False`. A generation-time polarity guard was prototyped and reverted because it repeatedly broke the previously green 9/9 family quota.
- **Decision:** The screen now covers main tasks plus scored pair variants in the CLI, report and multiseed evidence. The quota-miss retry condition was corrected so surplus counterfactual-based questions cannot bypass family scheduling. No answer-polarity rejection was added to generation; the honest screen operates on the complete evaluation set.
- **Consequence:** The final seed-42 run has 25 scored tasks screened with zero flags and 9/9 family targets met (two tasks per family). Passing this heuristic is necessary but not sufficient to prove that visual reasoning is required.

## ADR-026 - Tighten synthetic connection-role contracts and trace external knowledge

- **Date:** 2026-11-29
- **Status:** Accepted
- **Context:** Graph validation checked only port medium. A process edge could use a same-medium `PROCESS_OUT` port at its target, and control signal direction roles were not checked. The existing measurement association also accepted any signal-medium endpoint pair, although the current pattern generator models vessel measurement ports feeding pressure-transmitter measurement ports.
- **Decision:** Validate connection roles against edge direction and enforce the current vessel-to-pressure-transmitter measurement association. Record these checks as project profile rules, not quoted standards requirements. Keep the simplified legend, one-circuit exchanger, arbitrary tags, and unconnected off-page boundary IDs clearly scoped. Add source-traceable implemented and candidate records, linked to actual code/tests in `docs/RULE_TRACEABILITY.json`.
- **Consequence:** Invalid edge roles and reversed synthetic measurement associations now fail graph validation. No visual model-facing symbol or existing source artifact is changed. DEXPI/ISO/ISA/owner documents remain references, not a certification basis; a full DEXPI adapter and owner tag/line profiles remain future work.

## ADR-027 - Prioritize offline local VLM evaluation after M18

- **Date:** 2026-11-29
- **Status:** Accepted
- **Context:** The benchmark still has no real multimodal model measurements. The owner intends to use the laptop's reported Intel Iris Xe shared-memory GPU for local VLM testing and avoid paid API calls.
- **Decision:** After the expanded grammar milestone, verify the actual hardware/runtime and run a small offline image-capable model smoke evaluation before scaling to a larger model comparison. Candidate models, quantization, and llama.cpp Vulkan support must be rechecked against current official model/runtime documentation; the current recommendations are not measured PIDFactory results.
- **Consequence:** M19 should report actual GPU offload, shared-memory use, model/license/revision, latency, accuracy, family and pair metrics. Local inference still receives only PNG bytes and question; no graph, oracle, or answer key. No model download or evaluation was performed in M18.

## ADR-028 - Version expanded grammar without changing legacy defaults

- **Date:** 2026-11-29
- **Status:** Accepted
- **Context:** Adding enum values and rewrite operators to dynamic defaults would silently change seeded tasks and make old configuration replay ambiguous.
- **Decision:** Keep the original six motifs and five operators in `legacy_v1`. Require explicit `expanded_v2` to select the two compositional motifs, equipment-stage rewrite and new path/branch question templates. Persist the profile in run configuration and graph metadata; retain explicit custom lists.
- **Consequence:** Existing default configurations preserve their motif/operator lists. The expanded profile is a separate benchmark condition and its measured topology overlap must be reported.

## ADR-029 - Enforce capability labels at oracle-operation level

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Pattern and question-family routing can still select an operation that does not measure the requested capability. In particular, a generic reachability Boolean is not evidence of controlled multi-hop reasoning, and branch degree is not compositional comparison.
- **Decision:** For `diagnostic_v3`, pass capability-specific oracle-program allowlists into question generation and validate the selected operation before accepting a task. Add `multi_hop_connectivity` only to shortest-route-length tasks; add `compositional_logic` only to branch-route comparison. Keep counterfactual and layout labels dependent on their actual pair relation. Leave distractor resistance unsupported until a controlled distractor generator exists.
- **Consequence:** Existing motif-first candidate generation remains, but capability/program mismatches are rejected and counted. This is an incremental contract, not constructive capability-first synthesis. See `docs/evidence/diagnostic_v3_2026-12-01/CAPABILITY_COVERAGE.md` and `P0_FOLLOWUP_AUDIT.md`.

## ADR-030 - Validate saved-route contacts and size composition layouts

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Independent review of the preserved nested-composition SVG found three unauthorized contacts involving L016, although its archived quality report recorded zero segment intersections and zero fatal findings. The old endpoint-on-segment check exempted a touch whenever its coordinate matched any junction in the drawing; it did not require both edges to share that semantic endpoint. The composition also requested outlet coordinates beyond the configured canvas, causing component clamping and a backward, confusing route. Expanding only the SVG coordinate canvas then left the fixed raster aspect ratio too narrow, which cropped the inlet/outlet labels.
- **Decision:** Classify contacts from polylines parsed from the serialized SVG, using tolerances derived from the rendered stroke widths. Accept endpoint contacts only at a shared graph endpoint, process-process crossings only with a matching declared marker, and heterogeneous edge-type crossings only when their line styles are visibly distinct and the edges have no shared graph endpoint. The compact legend now states that differently styled lines remain separate at intersections. Composition canvas width and height expand independently from component, junction and label extents. Components directly attached to a junction may use that junction's local placement region; unrelated components retain wider clearance. Composition layouts center the hinted network in the usable sheet area. The nested example uses a wide raster/SVG aspect ratio suited to its actual network extent.
- **Consequence:** A regression test confirms that the archived report said zero contacts while a fresh audit identifies the exact L003/L016 and L006/L016 saved-SVG contacts. The corrected nested example was generated once and passed saved-run validation for one main task and its layout pair. Its native PNG has intact inlet and outlet evidence and a centered network. The focused visual/layout tests passed 21/21 before final integration, then 15/15 after the crossing-fixture update; the full fast tier passed 197 tests with 33 deselected. Ruff and mypy passed. This does not constitute independent human/domain review or universal readability certification.

## ADR-031 - Seeded composition synthesis and multi-constraint route questions

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** The recursive compiler was reusable but the nested production had been fixed, and existing constrained-route questions supported only one required and one excluded component. A more complex image alone did not guarantee a question that depends on the nested structure.
- **Decision:** Add `CompositionSpec` and deterministic sum/product construction for exact route-count trees, with bounded equipment/depth constraints and explicit infeasibility errors. The nested diagnostic production now uses its RNG to vary branch order, optional branch equipment, equipment types and shared equipment while retaining tested role anchors. Add `multi_constraint_route_exists`, which applies a required-component set and excluded-component set to bounded directed process routes and cross-checks route enumeration against a stateful DFS. Its question constructor records achieved route and constraint features; its negative candidate selection prefers two exclusions that are individually necessary.
- **Consequence:** A saved 13-component nested graph supports three routes and a two-level branch structure. On that same image, the question requiring E-5192 while avoiding V-3056 and XV-8524 is false; removing either exclusion makes it true. This is one family demonstration, not a broad topology benchmark. Generic `CompositionSpec` synthesis is a domain API and is not yet exposed as a CLI generation contract. Independent human answerability review remains pending.

## ADR-032 - Exact constrained route counts as a same-image reasoning ladder

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** A Boolean route-existence question does not expose how the valid route set changes as constraints accumulate. We need different reasoning levels on the same diagram without changing its visual evidence.
- **Decision:** Add `count_constrained_process_routes` with exact bounded simple-route counting over required/excluded process components. Independently count with a separate depth-first traversal and reject route sets exceeding the established bound. Add a question constructor and diagnostic_v3 operation routing. Questions specify a required component and zero to two exclusions; achieved candidate/permitted route counts and constraint counts are recorded.
- **Consequence:** The reviewed nested image supports a same-operation count progression of 2, 1, then 0 as exclusions increase from none to one to two. This controls image and operation while changing logical constraints, but it is one graph family and not an empirically calibrated difficulty scale.

## ADR-033 - Graph-certified directed-reachability intervention family

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** The project needs a first complete intervention family whose expected answers follow from graph semantics, with wording and visual layout held fixed. The earlier composition examples did not provide a complete truth table for interacting topology changes.
- **Decision:** Add a deterministic three-variable family, `A AND (B OR C)`, by reversing three declared junction-to-junction process edges. All eight states are generated. Components, junctions, labels, undirected topology, placement and question wording are held fixed; the intervention changes only the selected directed edge orientations. Each answer is evaluated against the compiled graph and checked against the declared truth table. Full-resolution PNG/SVG, semantic graphs, owner certificate and answer-free review ZIPs are stored under `docs/evidence/diagnostic_v3_2026-12-01/intervention_fingerprint/`.
- **Consequence:** The family demonstrates a reproducible graph-certified truth-table workflow and provides a blind-review packet. It is a small synthetic reachability experiment, not independent human review, model evaluation, proof of visual answerability, or a claim about physical process behavior. The review responses and model results remain pending.

## ADR-034 - Derive intervention dependencies from evaluated graph states

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** A truth table is useful, but does not directly expose when each edit is pivotal or which smallest edit sets change an outcome. Hardcoding the Boolean expression's known properties would not establish that the generated diagrams implement them.
- **Decision:** Derive context-specific pivotality and minimal changes from all eight graph-evaluated variants. The owner certificate reports contexts where toggling each edge direction changes reachability, minimal interventions from all-false to true, and minimal interventions from all-true to false. Blind ZIP entries now use fixed timestamps and metadata so identical image/question inputs produce byte-identical packages.
- **Consequence:** For this declared intervention space, enabling sets are `{A,B}` and `{A,C}`; disabling sets are `{A}` and `{B,C}`. These dependencies are bounded to the three modeled edge orientations and do not imply properties over arbitrary graph changes. Dependency tests, deterministic ZIP checks and the fast regression suite pass.

## ADR-035 - Compile bounded monotone dependency formulas into graph families

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** The intervention prototype supported one fixed three-variable graph and formula. Its seed changed tags but not the declared dependency structure, preventing comparisons across distinct logical functions.
- **Decision:** Add `VariableGate`, `AllOf` and `AnyOf` as a bounded monotone dependency specification and compile them through the existing serial/parallel composition compiler. A variable is represented by a declared reversible junction-to-junction process edge. Families support two through six unique variables, enumerate all `2^n` states, obtain answers from the graph oracle, and reject any state where the compiled graph disagrees with the requested expression. Seeded equipment choices and branch-context equipment vary the typed rendered graph without changing the family truth table. Dependency certificates now use the actual variable names and count.
- **Consequence:** The generated development gallery contains 24 validated variants across `A AND B`, `A OR B`, `A AND (B OR C)`, and `A OR (B AND C)`. This is still a direction-only, Boolean reachability prototype. It does not establish general intervention support, independent answerability, model findings or novelty.

## ADR-036 - Score intervention behavior at the family level

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Individual accuracy obscures whether a model tracks every variable or only a high-yield shortcut. The three-variable prototype allows an `A`-only prediction rule to reach 87.5% item accuracy while ignoring two branches.
- **Decision:** Add family-level metrics for assigned and answered accuracy, complete-family correctness, exact response-pattern agreement, per-variable pivotal comparisons, answer-preserving correctness and raw consistency. Add explicit majority, constant, single-variable and forward-count heuristic baselines, and rank the closest predefined baseline when every state has a valid prediction. Preserve abstentions, invalid responses, request errors and missing predictions as separate states.
- **Consequence:** The prototype family reports 62.5% for the majority/always-false baseline and 87.5% for the `A`-only and at-least-two-forward rules. These are exact calculations on synthetic oracle states, not measured model performance. Metrics are descriptive for a family and do not treat its variants as independent samples.

## ADR-037 - Exhaustively classify finite graph-level answerability

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** Hiding a visual relationship should make a question unanswerable only when feasible completions of that hidden relationship produce different answers. A mask alone does not establish ambiguity.
- **Decision:** Add finite completion enumeration over a complete intervention family. Given an exact observed/hidden variable partition, the evaluator returns determinate with the shared answer, underdetermined with two opposite-answer witnesses, or rejects malformed/incomplete family spaces. The current report evaluates hiding B under contexts where it is pivotal and where it is irrelevant.
- **Consequence:** The prototype provides an exhaustive graph-level completion certificate for this bounded family. It does not yet render masks, prove pixel-level equivalence between hidden states, represent arbitrary graph completion constraints, or establish model abstention behavior.

## ADR-038 - Certify hidden-edge image equivalence outside a raster mask

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** A graph-level hidden-state set is insufficient for visual answerability if layout or rendering differences reveal the hidden state. The image itself must present the same visible evidence for each declared completion.
- **Decision:** Compute the masked pixel rectangle from the saved edge route and SVG `viewBox`, apply the same opaque neutral mask to each completion image, and compare every pixel outside the mask exactly. Reject a case if the mask geometry differs or any visible pixels differ. Generate one masked image and one answer-free review ZIP per context; keep answer witnesses in a separate owner report.
- **Consequence:** Three contexts hiding B were built from the `A AND (B OR C)` family. Each has two graph-valid completions and byte-identical masked PNGs: one underdetermined, one determinate No, and one determinate Yes. These are pixel-equivalence checks for this finite synthetic family, not human answerability review or model results.

## ADR-039 - Separate image-resolution sensitivity from the frozen primary condition

- **Date:** 2026-12-01
- **Status:** Accepted
- **Context:** The primary cloud runner caps processor input at 1,048,576 pixels. Dense diagram text and markers may become less visible after dynamic resizing, but changing that cap in the primary run would confound comparisons with the frozen input condition.
- **Decision:** Preserve the primary 1 MP setting and add a distinct paired image-only sweep with 0.5, 1, 2, and 4 MP processor ceilings. Record native and processor-derived dimensions, grid cells, estimated visual tokens where exposed, area ratio, peak allocated GPU memory, and request latency. A separate owner-side analyzer projects SVG label font em sizes through the observed resize without exporting tags or answers. Because current images are 1800×1100, 4 MP is a ceiling beyond native source area, not added detail.
- **Consequence:** The resolution experiment is reproducible and isolated in its own outputs and metadata. Pixel-grid and nominal em-height measurements do not certify post-resize human readability. The current 24 inputs are variants of a small number of related graphs, not a replicated complexity sample; real model runs and native/processed visual review remain pending.

## ADR-040 - Make route enumeration exclusions and completeness explicit

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** The prior path enumerator could accept an excluded destination, could start from an excluded source, and returned at most 64 routes without telling callers whether that list was complete. Exact route-set questions and reasoning baselines could therefore rely on incomplete evidence.
- **Decision:** Excluded sources and destinations produce no route; the zero-length source-equals-target route exists only for an existing, permitted node. Simple paths are the supported semantics on cyclic graphs. Add `RouteEnumerationResult` and `enumerate_process_paths_bounded` to report completeness, explored states and termination reason. The list-returning compatibility function is complete when uncapped and raises `RouteEnumerationLimitExceeded` if an explicit cap truncates results. Exact callers with practical limits now fail closed; callers needing only an existence witness use bounded search.
- **Consequence:** Regression coverage includes excluded endpoints/intermediates, missing and zero-length endpoints, a 128-route layered DAG, exact-cap versus overflow behavior, and cyclic simple-path termination. This does not make exponential route enumeration scalable; larger exact counting should use DAG dynamic programming or a specifically bounded operation.

## ADR-041 - Require process conditions to select the instrumented vessel

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** The heterogeneous question named the vessel directly, so a respondent could ignore the process-route constraints while tracing instrumentation. The evidence contract also required the middle-valve positional baseline to match, introducing a predictable answer preference.
- **Decision:** Generate the question around a visible route marker and competing-vessel exclusions, while asking for the control valve linked to the vessel on that constrained route. The hidden oracle argument identifies that vessel, but its tag is omitted from the question. Accept only when route conditions select one vessel, process-only valve candidates remain ambiguous, and the oracle evidence includes the measurement and control-signal chain. Positional strategies remain reported diagnostics and do not define acceptance.
- **Consequence:** The question construction now requires process-route selection and typed instrumentation together within this supported two-branch profile. This is a generator-level evidence contract; it does not by itself establish that a vision model uses those relationships. The older matched signal-family artifacts remain immutable and were created before this wording change.

## ADR-042 - Derive the instrumented vessel from route constraints

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** The current route-plus-instrument question omitted the vessel tag from its prompt but still passed a hidden `vessel_id` to the reference oracle. That made the oracle answer depend on generator-supplied identity rather than deriving the vessel from the declared process evidence.
- **Decision:** Preserve `route_instrument_control_valve` as the historical v1 operation. Add `route_instrument_control_valve_v2`, which accepts source, destination, required and excluded process equipment only. It enumerates the supported route set, derives vessels on routes satisfying all constraints, rejects zero or multiple selected vessels, and then traces measurement and control-signal links. Supplying `vessel_id` to v2 is an argument error. Current research builders and the signal-family generator use v2.
- **Consequence:** New generated questions have no hidden vessel argument; the oracle's returned evidence still identifies the derived vessel. This is bounded to the existing supported process simple-route grammar and one uniquely selected vessel. Historical v1 records remain reproducible.

## ADR-043 - Freeze label geometry across signal intervention families

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** Earlier signal-assignment variants allowed the renderer to move labels around changed signal paths. The resulting label positions could reveal which valve was selected without tracing the signal.
- **Decision:** Render all semantic states provisionally, use their union of typed line geometry and crossing locations as label-placement clearance, then render each state using the same family-wide placement objective. The builder requires identical SVG label attributes, rejects SVG differences outside signal polylines, and checks decoded PNG differences against signal strokes only. The constructor no longer forces a middle-valve assignment. The evidence builder reports controlled-valve index frequencies over 256 constructor seeds and positional/tag-arithmetic baselines across every rendered state.
- **Consequence:** Source-locked evidence in `docs/evidence/instrument_signal_families_v4/`, generated from `cfe2b085bb9ce1487e773fe9a76b4113687846fe`, contains 4 families and 12 states across 3- and 4-valve-per-route topologies. Labels are fixed in all families; each first/middle/last positional baseline is correct on 4/12 states, nearest-valve is 4/12, and vessel-suffix-plus-one is 0/12. These are synthetic heuristic baselines, not model results or proof that no other shortcut exists. Raster corroboration is SVG-guided, not independent PNG typed-edge reconstruction.

## ADR-044 - Report exact-question baselines only on repeated question strings

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** Counting a unique question as correctly predicted by an exact-question lookup produces a misleading 100% score, even though no lookup result is available for an unseen string. Matched variants also need an automated check that the question remains fixed.
- **Decision:** Shortcut-screen v2 groups normalized exact question strings, reports lookup accuracy only on repeated groups with explicit coverage, and counts groups containing multiple answer classes. It audits that layout-invariant and topology-counterfactual pair members retain identical wording; layout-invariant pairs must also retain the answer.
- **Consequence:** The measure is explicitly a repeated-string resubstitution diagnostic, not a held-out question-only classifier or model result. The generated 12-task pilot has five repeated groups from answer-preserving layout variants and no answer-changing question groups, so it does not establish counterfactual sensitivity.

## ADR-045 - Make marker identity normalization idempotent across profiles

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** A newly generated 96-task balanced candidate passed generation but the saved-run verifier found terminal rewrite-hash mismatches on 12 tasks. Diagnostic composition had already neutralized marker labels under `neutral_all_profiles_v2`; a later task-stage pass recognized only `diagnostic_neutral_v1` and randomized junction labels a second time after rewrite hashes were recorded.
- **Decision:** Treat both supported neutral marker schemes as already normalized in `neutralize_marker_labels`. Preserve existing neutral marker identities when later geometry reconciliation invokes the task-stage normalizer. Add a regression asserting that diagnostic rewrite graphs remain unchanged under the second pass.
- **Consequence:** Marker normalization no longer mutates graph identity after rewrite provenance is committed. The 96-task candidate generated before this fix remains rejected and must be regenerated; no validity claim is transferred from the old run.

## ADR-046 - Freeze a graph-family-grouped common development set

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** Separate experiment galleries were not a usable common evaluation set. The first balanced 96-task generation exposed a rewrite-provenance defect and failed saved-artifact validation, so it could not be used.
- **Decision:** After fixing marker-normalization idempotence, replay the same seed and freeze the validated 96-task, nine-operation result as a development dataset. Group the five answer-preserving layout variants with their source graph by semantic graph hash; reserve approximately 20% of graph-hash groups as holdout. Preserve its generation config, validation, shortcut and diversity reports, provenance and artifact hashes.
- **Consequence:** The replay has 96 graph-hash groups, 45 typed topology classes, 96 accepted questions and 5 additional layout variants; all 96 tasks and 5 pair variants pass saved-byte validation. The holdout is graph-family grouped, but typed topology classes overlap and the set has no answer-changing intervention families, certified answerability, model results or human review. It is not presented as the final validated research benchmark.

## ADR-047 - Prepare blinded answer-first review materials for the development set

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** Automated graph and rendering validation does not establish that people can read the synthetic diagrams or interpret the questions as intended.
- **Decision:** Export all 96 development tasks and 5 layout variants through the existing blind-review exporter. The package contains neutral IDs, PNGs, questions and answer types. Keep the owner mapping outside the package under the git-ignored `runs/` directory.
- **Consequence:** A 101-item answer-first package is available at `docs/evidence/human_review_common_development_v1/`. No human responses have been collected, and author inspection does not count as independent review.

## ADR-048 - Add a dense process-sheet pattern to the expanded grammar

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** The standard generator's examples were sparse and mostly simple serial or parallel arrangements. The user requested generated engineering sheets with multiple process subsystems, instrument bubbles, control relationships and competing connections, rather than decorative mock illustrations.
- **Decision:** Add `dense_process_sheet` to the opt-in `expanded_v2` pattern registry. The builder creates a typed graph of three process trains, each with a nested two-route exchanger/valve alternative, a measured vessel, two downstream control valves, a transmitter and controller. Controller target selection is seeded and independent of valve order. The standard question generator uses the route-derived instrument oracle; the ordinary CLI, renderer, graph checks, saved-artifact checks and paired-layout output remain in use. `legacy_v1` remains unchanged.
- **Consequence:** One standard CLI run produced 33 components, 48 typed connections, eight junctions and six directed process routes in one accepted attempt. Graph, oracle, geometry, image, visual-quality and raster checks passed, and the subsequent saved-run `validate` command passed on the persisted image and task. The resulting image is a synthetic educational schematic using project-owned glyphs, not a standards-conformant plant drawing. No model response or human review is claimed for this new task.

## ADR-049 - Add a port-aware functional-region profile

- **Date:** 2026-12-03
- **Status:** Accepted
- **Context:** The existing serial/parallel graph grammar cannot express distinct flow connections through multi-port equipment. Collapsing a multi-port heat exchanger to one component node can incorrectly connect independent circuits. The user requested original generated process sheets composed from functional regions, with both visual complexity and correct ground truth.
- **Decision:** Add opt-in `industrial_dense_v1` with a schema-v2 port graph, distinct attachment offsets, dimensions/orientation, port media/circuit IDs and explicit internal transitions. Compose separation, exchanger/bypass, parallel-pump and instrumentation regions, then route their visible typed connections with the existing layout/validation stack. The instrument question derives the first vessel downstream of the required exchanger from complete constrained port routes, then traces the visible measurement/control chain. Legacy schema-v1 graph projection and profile behavior remain available.
- **Consequence:** Three new 24-component images (32 connections each) were saved and passed standard saved-byte validation. The independent-circuit regression demonstrates the owner-node projection's false cross-circuit reachability and the port graph's correct behavior. The recorded run accepted 3 tasks in 17 attempts; 14 candidates failed layout feasibility. The accepted tasks share one typed topology class, use simplified project-owned glyphs, and have no new model responses or human review. This is M1, not general industrial grammar support.

## ADR-050 - Pack experimental process regions with a staggered macro layout

- **Date:** 2026-12-06
- **Status:** Experimental
- **Context:** The first 50-symbol mesh experiment used unconstrained global spring/repulsion coordinates and discarded authored route hints. Nodes accumulated at canvas boundaries, leaving a large central void and producing hundreds of fatal geometry findings. The authored two-by-two layout preserved local routes but left excessive empty bands between process regions.
- **Decision:** Keep typed semantic graph composition and local port-aware routes fixed. Compute macro region spacing from estimated branch stages, pack regions on a deterministic staggered grid, and reduce vertical cell pitch. Preserve seeded origin jitter, explicit inter-region topology and all existing geometry/visual gates. Keep the unconstrained force mode as a rejected diagnostic only.
- **Research basis:** Adapt connector-compatible motif composition and bounded generation-history ideas inspected in pyDEXPI; use SFILES2's explicit branch/cycle representation as a topology reference; retain PIDFactory's port-aware renderer and raster/vector validation. No third-party source code or data was copied into PIDFactory. pyDEXPI source is AGPL-3.0 and was excluded from code reuse; SFILES2, pid-parser, Mind's Eye and VSP source repositories declare MIT; PIDQA declares CC0; Visual Cipher Bench declares Apache-2.0 for project code but separates puzzle-content licensing. These declarations do not automatically license every bundled dataset or third-party file.
- **Consequence:** The latest 50-symbol candidate is under `runs/irregular_network_region_v4/`. Graph and oracle checks pass, but artifact visual quality rejects it with ten `false_junction` findings. The region layout is therefore a promising visual experiment, not an accepted benchmark image. This remains separate from legacy and expanded production grammar defaults.

## ADR-051 - Separate dense-hybrid topology from layout and compose functional motifs

- **Date:** 2026-12-06
- **Status:** Experimental
- **Context:** The first regional mesh rendered four nearly identical two-row trains with a large center void. Moving the same modules closer caused false junctions, so reducing spacing alone was not a safe quality improvement. The user approved unrestricted use of ideas from the locally collected research code for this personal experiment.
- **Decision:** Keep `layout_style` and `topology_style` independent. The dense hybrid layout uses a compact, staggered two-column macro arrangement and explicit side-exit routes from shared headers. The optional dense-hybrid topology adds two long-range inter-region transfer edges, and its routing profile permits proper line crossings only as explicitly reconciled non-connected crossing markers. Regional process units now use different authored equipment sequences and different bypass/cross-tie motifs for separation/recovery, pump distribution, heat recovery and interconnected regions. Preserve the ordinary regional profile and all production registries.
- **Research patterns applied:** Use pyDEXPI's compositional process-motif idea, SFILES2's explicit branch/cycle representation, Mind's Eye's deterministic generator/answer separation, and pid-parser's independent raster-graph reconstruction as a future validation reference. The current milestone uses the first three ideas; it does not yet implement pid-parser-style raster reconstruction. The renderer and semantic graph remain PIDFactory-owned.
- **Consequence:** `runs/irregular_network_dense_hybrid_v6/` contains an accepted 50-component sample with 41 junctions, 109 connections and 11 explicitly marked non-connected crossings. Graph and oracle checks pass; geometry, artifact quality and raster validation report zero fatal findings. A same-seed layout-only regression confirms that changing between regional and dense-hybrid layouts preserves components, junctions and connections. The hybrid sample is still visually regular and is not claimed to be industrially realistic or standards-conformant. This remains an opt-in experiment.

## ADR-052 - Add generic pivotal process-edge removal pairs

- **Date:** 2026-12-06
- **Status:** Experimental
- **Context:** Existing counterfactual support focused on a bypass-specific mutation. The benchmark needs a reusable way to test whether a single visible process connection is pivotal to an answer, while holding the question and all other semantic graph content fixed.
- **Decision:** Add `make_edge_removal_counterfactual_specs` in `src/pidfactory/pairs.py`. It accepts an explicit process-pipe edge and source/target (plus optional avoided node), recomputes both states with the registered oracle, independently checks reachability algorithms through that oracle, and returns a pair only when the base answer is true and removal makes it false. Invalid edge kinds and node selections raise clear errors; non-pivotal removals return no pair. Add a frozen local family builder under `scripts/build_industrial_intervention_family.py` that renders and saves both states with answer keys in the git-ignored run area.
- **Research basis:** Apply controlled counterfactual testing from visual reasoning benchmarks and preserve PIDFactory's graph-grounded answer logic. The builder borrows no external source code. Each state still passes PIDFactory graph, oracle, geometry, image, visual-quality and raster validation.
- **Consequence:** `runs/industrial_intervention_family_v1/` contains a 50-component, 41-junction example. Removing only `M02_B01_BYPASS` changes the same reachability question from true to false. Both rendered states pass every automated artifact validation layer. The image remains an experimental, modular synthetic drawing; visual inspection shows substantial whitespace and repeated process motifs. No model evaluation, independent human review, or industrial engineering acceptance is claimed.

## ADR-053 - Keep crossing identifiers internal and improve branch arrow spacing

- **Date:** 2026-12-06
- **Status:** Experimental
- **Context:** Visual review of the first mesh counterfactual found coordinate-like `X@...` text labels, arrowheads crowded by tap junctions, and a repetitive/sparsely packed layout.
- **Decision:** Do not add crossing IDs to the visible label-placement list; retain them as internal geometry and SVG verification IDs. Center flow arrows within their selected straight run. Increase authored stage spacing, reduce macro row stagger, and bring instrument bubbles closer to their measured vessels in the opt-in mesh experiment. Version the changed mesh layout metadata as v2. Add same-raster pair comparison at a per-channel difference threshold of 50 and generate matched close-ups around changed pixels.
- **Consequence:** Both v2 pivotal-edge images pass all existing automated artifact checks. At 5,000 × 2,026 pixels, 2,823 pixels exceed the threshold (0.0279%), confined to one local bypass region. Visible crossing coordinates are gone. The drawing remains visibly synthetic and repetitive, its interior whitespace is not eliminated, and its 16-unit labels may become small when a consumer resizes the raster substantially. This is still development evidence without model results or independent human review.

## ADR-054 - Reject three-branch 50-symbol mesh packing

- **Date:** 2026-12-06
- **Status:** Rejected experiment
- **Context:** To reduce repeated two-branch modules, an experimental 50-symbol topology composed three larger regions with three branches each and one long-range transfer.
- **Decision:** Keep the candidate and its reports under `runs/industrial_intervention_family_v3_verified/` for diagnosis, but restore the generator default to the v2 four-region topology. Do not suppress or waive false-junction findings.
- **Consequence:** The candidate reached PNG rendering and passed graph, oracle, geometry, image, and raster checks, but the independent visual-geometry audit found six fatal `false_junction` contacts. The candidate is rejected. The validated v2 example remains the active experimental baseline; reducing motif repetition needs a different packing/topology design.

## ADR-055 - Verify crossing markers without visible generator labels

- **Date:** 2026-12-06
- **Status:** Accepted
- **Context:** The benchmark renderer stopped printing coordinate-derived crossing IDs, but saved-run verification still required every crossing ID as visible SVG label text. Generated artifacts therefore failed end-to-end verification even though their crossing glyphs retained machine-readable IDs and passed geometric checks.
- **Decision:** Verify crossing identity through dedicated SVG `data-role="crossing"` markers and their IDs. Where a crossing has a neutral `M-####` marker tag, render that answer-neutral tag so questions can point to a specific marker; never render coordinate-derived `X@...` IDs. Require visible text for equipment, junctions and neutral marker tags, and reject unexpected label elements.
- **Consequence:** Crossing coordinates and internal IDs no longer appear as text in model-facing diagrams, while neutral marker references remain usable for crossing questions. Saved SVG verification checks marker count, identity and graph correspondence. Added regressions for coordinate-label absence and saved-SVG validation.


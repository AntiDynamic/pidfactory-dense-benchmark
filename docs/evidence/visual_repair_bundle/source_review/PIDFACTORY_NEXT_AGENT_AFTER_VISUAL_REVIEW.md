# PIDFactory continuation prompt — M10–M14 after independent visual inspection

**Repository:** https://github.com/priyanshuchawda/pidfactory-visual-benchmark  
**Latest reviewed head:** `e8aefb5ec714387d055112c97728d42c2cd28872` (human-review ZIP committed). The M5–M9 implementation is `abe100e9edef6c6a93240dfa439f526c606c700d`. Verify fresh HEAD before editing.  
**Input visual report:** `PIDFACTORY_VISUAL_REVIEW_20_IMAGES.md` (provided alongside this file).  
**Input images:** the 20 PNGs in the user's review bundle, committed as `docs/evidence/human_review_bundle.zip` or provided separately. Locate by filename and inspect real pixels.  
**Scope:** Continuation and targeted repairs of a working Python factory, **not** rewrite.

## You are the autonomous implementation and adversarial QA engineer

The prior agent completed M5–M9 with **144 agent-reported passing tests**, deterministic seed replay, four-run evidence, nine family quotas, saved-byte verifier, classifier reporting zero fatal visual violations, and zero-cost mock evaluation. DO NOT discard those features or retroactively claim they are false. However, an independent visual inspection of 20 generated PNGs uncovered multiple **real perceptual defects missed by machine checks**. Treat the accompanying visual report as test evidence, and reconcile it with the current source code and artifact schemas.

**Important review status:** An AI visually inspected the images. This is **NOT accredited industrial P&ID engineering approval and NOT human sign-off**. Preserve `HUMAN_SIGNOFF: PENDING` and `DOMAIN_EXPERT_SIGNOFF: PENDING`, and record that `AI_VISUAL_REVIEW: COMPLETED_WITH_BLOCKERS`. Do not fabricate a human signature. Ask the owner to sign off only after defect repair and another visible review.

**Mandatory starting action:** Read `AGENTS.md`, actual source and tests, `docs/VALIDATION_EVIDENCE.md`, ADRs and all review report cases. Unpack the review ZIP (read it; do not overwrite). Confirm source revision, enumerate all PNGs, reproduce at least 2 high-severity visual issues from the current source **before** fixing. Produce side-by-side before/after artifacts. Do not spend the session solely planning.

## M10 — Fix the visually detached INLET terminal markers (blocker)

**Observed:** every reviewed drawing with an `IN-###` double-bar inlet marker shows the two vertical bars near the left but the actual process pipe begins significantly farther right. In the screenshot `bypass-121.png`, marker and pipe are separated by a plainly visible gap. The saved graph/port anchor can be correct despite the visible glyph disconnection. `crossing-381`, `exchanger_bypass-151`, and `split_merge-281` reproduce the same pattern.

**Code to audit:** `src/pidfactory/render.py::_component_symbol` treats `INLET` and `OUTLET` identically, with bars drawn at `box.x`. `src/pidfactory/layout/geometry.py::Rect.port_point` and `src/pidfactory/layout/routing.py::endpoint_point` locate edge endpoints separately. The INLET's right-side port need not coincide with bars drawn on box's left side. This is a mismatch between **visible symbol geometry and invisible logical port geometry**, not a failure of the graph oracle.

Implement:
1. Define explicit `visible_terminal_anchor` / graphic attachment contract per terminal symbol, rather than relying on logical box boundary alone. Prefer a symbol placement where INLET drawn bars meet the incoming/outgoing visible process stroke and OUTLET is symmetrically correct. Preserve original and existing `data-*` provenance semantics and correct orientation.
2. Define and document whether double bars represent off-page continuation, process boundary, or plant battery limit. The legend must give a clear meaning. Do not arbitrarily claim ISO/ISA compliance.
3. Add a new persisted-artifact validation gate for **actual SVG visible strokes**: the final SVG path must touch an authorized terminal symbol stroke/anchor to within a project-defined pixel tolerance. Merely matching invisible port-anchor x/y does NOT pass this check. If the marker is drawn at an offset, reject.
4. Add **negative mutation**: move the visible INLET marker 40–100px while leaving the graph, bounding box, and port anchor unchanged. `pidfactory validate` and direct quality audit must reject, with code e.g. `visible_terminal_discontinuity`. A missing terminal glyph or a false extra stub must similarly fail.
5. Render side-by-side before/after `bypass-121`, `crossing-381`, `exchanger_bypass-151`, `split_merge-281` and one OUTLET-only/terminal-control example. Assert correct PNG appearance, not just data-role metadata.

**Gate M10:** zero visible terminal gaps on all accepted relevant diagrams, all corrupted terminal glyphs rejected, and graph semantics/answers unchanged by a purely visual correction. Do not simply fill the gap by drawing an untracked fake process pipe; trace every visible stroke to a formal connection/terminal glyph.

## M11 — Remove text/line and dense-geometry collisions at actual raster size

**Observed reference files:**
- `measurement_control-211-rw4e0255ce.png`: tag `JW-RW027-00a` interferes with vertical pipe/junction; valve and dashed signal crowded.
- `measurement_control-371-rwc5bec7eb.png`: tag `JW-RW003-00b` visibly crosses an upright process pipe; nearby valve labels crowded.
- `measurement_control-421-rw57f05f19.png`: dense signal/valve/junction label regions.
- `crossing-441-rw6830ca7c.png`: `JW-RW007-01a` and valve labels crowd the physical pipe arrangement; a crossing marker requires careful visibility.

**Code to audit:** `layout/planner.py`, `layout/routing.py`, `layout/quality.py`, `layout/geometry.py::estimate_text_width`, `render.py`. The machine-reported `zero fatal` is not sufficient. The review must be able to explain why reported `label_pipe_occlusion=0` did not flag the displayed collisions.

Required approach:
1. Reproduce the same graph/artifact from **saved run** if available; for cases only in ZIP, use the bundled SVG/graph metadata or reconstruct a deterministic regression fixture representing the defect. Don't claim an exact seed replay if no seed was provided.
2. Make all labels, relevant glyph shapes, signal paths, port areas, junction and crossing markers explicit obstacles to routing and placement. Use deterministic bounds for labels from real font metrics (Pillow font.getbbox / fontTools / supported font measurement), backed by a **separate raster-mask inspection** at final PNG resolution for text-vs-pipe/shape conflicts. SVG bounding-box approximations alone are insufficient. Be careful with anti-aliasing, layering, whitespace and deliberate glyph internal connections.
3. Reserve **collision-free corridors** around valves, control instrument link locations, and process junctions; prevent routing through a non-owning label or into a glyph except via authorized port.
4. Joint bounded search: place components -> place junctions -> route pipes -> route signals -> place labels -> score -> reroute or relayout if needed. The algorithm may iterate/optimize, but must terminate with detailed `layout_infeasible` diagnostics. Do not silently accept a lower-scoring collision.
5. For label placement, consider eight directional candidates around each relevant symbol, leader-line only if unambiguous and explicitly declared, and stable tie-breaking. Preserve question evidence IDs and full tags, avoid arbitrary text truncation.
6. Save per-image min text/pipe clearance, min symbol/label clearance, number of label retries, route reroutes and exact rejection reasons. Separate fatal from allowed owner contacts.
7. Add mutated SVG **and actual PNG** regression tests: shifted label onto pipe, long tag entering junction marker, pipe routed across controller tag, falsely accepted crossing marker, and removed glyph elements. Test whether the saved-byte verifier catches them. Include at least 2 real cases in `tests/negative` and pin seed outputs if practical.

**Gate M11:** sample review images no longer show important text overlapping unrelated piping or valve/signal interactions. 0 unapproved label/glyph/route collisions across accepted 4-seed evaluation. Rejection counts and performance impact reported. Existing tests continue passing.

## M12 — Validate the intended visual reasoning, not just the data

**Visible pair samples:** `bypass-471(1).png` vs `bypass-471-counterfactual.png` (upper route removed), and `crossing-941-rw0f4b6ea5.png` vs `crossing-941-rw0f4b6ea5-mirror.png` (upper/lower routes rearranged). The latter is a reasonable *candidate* invariance pair; exact oracle and graph equality still require proof. Review report notes J-472 and J-474 remain visually prominent on a straight route in the counterfactual.

Implement:
1. Produce an **audit-only question gallery** that for each task shows its actual model-facing PNG, question text, typed answer, accepted alternatives, program and arguments, visible support highlights from an image-only overlay, and source graph route. Never expose these in model-facing assets.
2. For each question family, find at least one positive and negative case where applicable; reject questions about hidden valve states or unsupported real-world plant conditions.
3. For crossing/junction tasks: ensure the corresponding marker **actually exists visibly** at sufficient size and is named in the legend. Do not infer from filename `crossing` that a particular question is adequately grounded.
4. For pairs: store exact graph diff, fixed-source and result hashes, changed semantic relations, before/after accepted answers. For layout-invariant pairs, preserve graph semantics and correct tag mappings. **Hold exact page framing constant** for minimal counterfactuals where feasible.
5. Implement a review export with at least 5 adversarial pairs and 9 question-family evidence examples; audit/score confusion explicitly, not a vague 'looks good'. Incorporate reviewer findings into repeatable tests.
6. Remove visually redundant degree-2 junction markers only where their removal is semantically safe and the model-facing legend remains truthful; preserve stable IDs for audit or rename appropriately. Be careful: an apparent degree-2 node might encode a physical boundary that must remain shown.
7. Ask a separate agent or human to answer sampled image-only questions blind; compare against exact oracle; document disagreements (no assumption that second agent is infallible). Do not claim independent *human* review without a human.

**Gate M12:** every tested task's intended relevant symbols, tags and connections are visible and question-specific evidence is inspectable. No oracle leakage or false answer shortcuts created by labels, filenames, sequential tag assignments or audit overlays. Pair claims supported by exact stored data.

## M13 — Meaningful engineering-constrained diversity and usable evaluation framing

Do not compensate for the prior defects by creating 10,000 cosmetic duplicates. The sample images show repeated bypass and exchanger variants with only tag changes.

Implement:
1. Compare structure-class counts using typed isomorphism and compare **visual layout classes** independently; report repeated seed motifs vs genuinely altered process relationships.
2. Add a few reviewed process grammar productions **only after M10–M12 are green**, e.g. independently valid multi-stage equipment chains, multiple separate pressure/instrument associations, branch paths or bypass placements. Each new pattern needs port/connection contracts, assumptions, independent oracle test, negative mutation and visible example. Avoid arbitrary cross-schematic connections or process-safety claims.
3. Use graph/visual complexity constraints to create beginner, intermediate and difficult **structural proxy** buckets; clearly label them *not calibrated to real VLM performance*. A more difficult drawing must retain readable text and correct junctions; ambiguous images are invalid, not hard.
4. Dynamic visual framing: crop/scale occupied scene using a fully measured content bbox and protected footer/header. Maintain stable relative framing for counterfactual pairs; verify model-input pixel legibility. Don't sacrifice fonts to fill canvas.
5. Audit numbering patterns: visible sample tags appear related by sequential numbering. Verify whether text-only models might exploit tag regularities even when obvious prompt leakage checks pass; improve tag generation without sacrificing internal reference consistency or owner-convention scope.
6. Report degree/path-depth/branch/cycle/crossing distributions and class-size histograms; freeze holdout seeds before model experiments. Evaluate `screen-shortcuts` limitations honestly; a text-only live baseline requires separately authorized use.

**Gate M13:** demonstrated new accepted structural classes plus noncosmetic layout variants on 4+ seeds. Publish exact changed class counts and failure cases. No degraded M10–M12 validity.

## M14 — Evidence, release gate, and safe next-step evaluation

1. Re-run locked installation, Ruff lint/format, mypy, complete pytest, `doctor`, `self-test`, offline demo, two-seed generate/validate/report, five or more adversarial negative cases, saved-byte replay, multi-seed and holdout checks, `review-pack`, `analyze-diversity`, `screen-shortcuts`, mock evaluation. Report executed commands, exit codes, generated task counts, accepted/rejected breakdowns, and actual timing/cost.
2. Preserve user's owner-authorized small commits and direct push to `main` (without force push); make no repository visibility/credential policy changes.
3. Compare old and new SVG/PNG artifacts side by side. Put changed images and an updated `AI_VISUAL_REVIEW_REQUEST.md` inside a `docs/evidence/` review bundle. Include exact file names and questions; user can visually sign off after inspection.
4. Do not mark `HUMAN_SIGNOFF` or `DOMAIN_EXPERT_SIGNOFF` completed until the actual human reviewer provides approval. Distinguish `VISUAL_AUTOMATED: PASS` / `AI_VISUAL_REVIEW: AWAITING_REVIEW` / `HUMAN_SIGNOFF: PENDING`.
5. Continue **zero-key, zero-spend, offline-first**. The current mock evaluator is a transport/scoring demonstration, **not real AI model testing**. You may implement inert provider SDK adapters or dry-run cost estimators if time permits, but **no provider calls or paid requests** without explicit authorization from owner. Never invent actual accuracy on VLMs.
6. Do not claim ISO, ISA, PIP or DEXPI conformity, industrial safety or process design adequacy. Preserve synthetic disclaimer and specific scoped engineering assumptions.
7. Update `docs/DECISIONS.md` with new ADRs and `docs/VALIDATION_EVIDENCE.md` with measured results and explicit limitations. Add comparisons with the original 20-file review; don't claim the old review itself is sign-off for the new output.

## Definition of done and evidence expected

- New persisted-visual validation catches a moved terminal glyph despite preserved invisible port metadata.
- The four high-priority dense images are either fixed (equivalent source diagrams) or replaced with evidence-backed repeatable regression fixtures; no masking pipe/text overlaps in accepted images.
- Counterfactual and mirror pair audit cards include exact image, question, correct answer, graph diff/invariance evidence and clean overlays.
- All 6 seed patterns and supported rewrite operators have fresh, visible, reviewed image examples; enough nontrivial variations demonstrate structural breadth.
- End-to-end offline demo remains reproducible; original tests plus new negative tests pass. CI green verified at final HEAD.
- `HUMAN_SIGNOFF` remains pending until someone actually reviews final images.
- Final report identifies new commits, commands/tests actually run, file paths, structural diversity and error rate, and remaining gaps. If any milestone cannot be completed, deliver a green partial improvement with honest limitations rather than faking green results.

## Essential agent instruction to paste in chat

> Continue PIDFactory from latest `main`. Read `PIDFACTORY_VISUAL_REVIEW_20_IMAGES.md` and this M10–M14 prompt. Do not rewrite the project. The new visual audit found detached inlet glyphs and severe label/route collisions that pass existing automated gates. Reproduce those issues, add failing persisted-image regression tests, then fix renderer, geometry checking, routing/label placement, and benchmark evidence in that order. Validate and inspect real PNGs, preserve offline determinism, and push small verified commits. Do not call paid APIs or claim human/domain sign-off. Complete as many milestones as feasible without stopping at planning, and report exact measured results.

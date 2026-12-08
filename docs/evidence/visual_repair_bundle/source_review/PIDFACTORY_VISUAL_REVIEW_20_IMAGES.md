# PIDFactory: visual review of 20 generated P&ID images

**Review date:** 2026-11-24  
**Repository:** https://github.com/priyanshuchawda/pidfactory-visual-benchmark  
**Code basis:** commit `abe100e9edef6c6a93240dfa439f526c606c700d` (M5–M9); current observed repository HEAD at review time `e8aefb5ec714387d055112c97728d42c2cd28872` adds the packaged human-review bundle only.  
**Basis:** all 20 full-size user-uploaded 1600×1000 PNGs listed below, plus verification of the current `src/pidfactory/render.py` and `src/pidfactory/layout/quality.py` source.  
**Reviewer identity:** AI visual inspection by ChatGPT. **This is NOT independent human/domain-expert sign-off.** Preserve `HUMAN_SIGNOFF: PENDING`.  
**Review outcome:** **CHANGES REQUIRED; visual benchmark release not approved.** This outcome is limited to inspected screenshots. No source graph, exact question text, task JSONL or answer key accompanied these 20 image attachments, so image-to-oracle correctness and all real engineering claims remain unverified.

## Findings ranked by severity

### BLOCKER-01: inlet glyph-to-pipe visual discontinuity (high confidence, repeated)

Across every reviewed family with a standalone `IN-###` port symbol, the `IN` double-vertical-stroke glyph appears near the left margin while the process pipe starts **farther right with a visible blank gap**. Examples: `bypass-121.png`, `bypass-471(1).png`, `crossing-381-rwc8605f39.png`, `exchanger_bypass-151.png`, `split_merge-281.png`. The two small bars and the drawn process line do **not touch**. The viewer cannot reliably read this as a single physically drawn line continuation without an extra convention, and no such convention appears in the legend.

**Likely code cause:** in `src/pidfactory/render.py`, `_component_symbol` draws both INLET and OUTLET boundary bars at the *left* of the logical component box, while process edges terminate at declared port anchors. An inlet's right-side port can therefore be geometrically correct in the graph and SVG anchor yet be visually detached from the bars at the left of the invisible box. The outlet's left-side port happens to be drawn at the glyph boundary. This is not captured by checking only `data-box`, invisible port anchors and edge endpoints.

**Required remediation:** make terminal glyph geometry and attachment point coincide consistently. E.g. render INLET boundary bars at the actual inlet component's process-side port or render a visible internal continuation segment from that port to the boundary bars, with a documented legend; ensure OUTLET symmetry. Be clear whether double bars mean an off-page battery limit vs a process inlet. Add *independent visible-glyph-to-line continuity* checks based on parsed SVG lines, not only logical port rectangles. Test a deliberately displaced boundary marker while the port anchor stays unchanged: validator MUST fail. Inspect original rendered PNG.

**Impact:** This is a **visual-evidence defect**, potentially corrupting `connected`, `path` and `bypass` questions if the pictured inlet boundary is part of the question.

### HIGH-02: complex labels overlap actual process routes and junctions (high confidence)

Clearly visible examples:

- `measurement_control-211-rw4e0255ce.png`: `JW-RW027-00a` traverses an upright pipe and the nearby branch; `XV-RW027-00m` crowded into the valve/arrow region. Several lines and instrument signals converge tightly enough to confuse a reader.
- `measurement_control-371-rwc5bec7eb.png`: `JW-RW003-00b` intersects/overprints a vertical line, nearby valve and junction; `XV-RW003-00m` crowding.
- `measurement_control-421-rw57f05f19.png`: long labels for rewritten junctions and valves are crowded into the control-signal and piping area.
- `crossing-441-rw6830ca7c.png`: `JW-RW007-01a` / related long junction tags collide with route geometry and adjoining tags.

**Likely code vulnerability:** a label can be assigned a bounding box and still visibly mask an unrelated line because text width estimates, geometric clearance and final drawn glyph extents differ; some tests may allow a routed line crossing a label region after the labels were placed. The stated `zero fatal` assertion is a statement about this validator's **coverage**, not proof of optical legibility.

**Required remediation:** Treat all question-relevant text as obstacles *during* layout and routing. Use actual bundled font metrics (`Pillow`/fontTools) or separately rasterized text masks, not a sole approximate `len(text)*font_size*0.62` rule. Validate final saved SVG **and** rendered PNG layer/collision masks. Define explicit exceptions only for intentionally attached parts, not arbitrary neighbor routes. Add invalid fixtures reproducing at least four uploaded cases with stable IDs. Reject/regenerate layouts that cannot accommodate labels rather than shrinking text below readable limits.

### HIGH-03: crowded rewritten process geometry can be visually misleading

- `measurement_control-211`, `measurement_control-371`, `measurement_control-421`: parallel branches and crossing markers are tightly stacked, with signal lines close to process lines and visually close valves.
- `crossing-441`: multiple nearby valves, a white crossing marker and long tags make correct interpretation fragile.

**Required remediation:** implement clearance-based penalties as **hard constraints for acceptance**: minimum separation between distinct process segments unless an explicit graph junction; separate signal/process edges; minimum distance from non-owner text to glyphs/ports/markers; no collinear edge overlaps except audited legitimate shared segments. Report per-image *minimum clearance* and unambiguous region IDs. A renderer should never 'solve' routing by making a semantically separate pipe visually merge with a neighboring one.

### MEDIUM-04: semantic/visual diversity gap in samples

The four bypass samples `bypass-121`, `bypass-471`, `bypass-551`, and `bypass-581` share effectively the same basic two-valve parallel route and layout with tag changes. `exchanger_bypass-151`, `exchanger_bypass-801`, `exchanger_bypass-841(1)` are likewise nearly identical visually, as are split/merge diagrams. The project now reports structural variation across seeds; this small review set nevertheless demonstrates that many outputs **look** very similar. Cosmetic tag differences are not reasoning diversity.

**Required remediation:** add documented *engineering-constrained process subgraph composition* (not arbitrary random pipes) and stratify by structural topology **and visual arrangement**. Avoid overly many near-duplicate questions/images in the model evaluation set. Report canonical topology classes, layout signatures, pattern distributions, and graph-based complexity vectors separately. Provide easy/medium/hard **validated** examples. Avoid promising a fixed number of topology classes or industrial realism without evidence.

### MEDIUM-05: excessive whitespace and limited diagram scale

The engineering content often occupies only the middle portion of the 1600×1000 image; legend and top warning occupy the edges. On mobile/screens with image resizing, tags and small symbols may become hard to read. Some sparse images are clear, but inefficient framing may waste visual token budget.

**Required remediation:** content-aware framing and scale based on **all** visual bounds (symbols, labels, routes, legend). Maintain reserved margins and a consistent page footer. For paired diagrams, hold framing/scale fixed so counterfactual edits change only intended relations. Test at both native resolution and the effective image resolution sent to an inference provider. Preserve crisp text and a minimum visual font size. Do not simply crop away context.

### MEDIUM-06: model-facing legend presentation and crossing semantics

The bottom legend joins several sentences on one line and places symbol swatches far away. The phrase `Open marker: line crossing (not connected)` is a **project-defined symbol convention**, not proof of universal standard practice. In `crossing-441`/measurement-control samples, the open marker is small relative to surrounding piping. A real evaluation model needs a clear, consistent, locally defined convention.

**Required remediation:** make a compact, well-aligned legend of actual swatches and meanings; ensure it doesn't inadvertently answer a task with color-coded highlighting; consider a junction/crossing contrast pair to confirm the marker is discriminable at evaluation resolution. Never claim universal ISO/ISA conformity from a local legend.

### MEDIUM-07: counterfactual and mirrored pair review (preliminary)

- `bypass-471(1).png` vs `bypass-471-counterfactual.png`: the upper bypass branch is visibly removed. This is a valid-looking **qualitative** counterfactual for a question about depicted alternative routing. However, junction labels/dots `J-472` and `J-474` remain on a single remaining route and are unnecessarily prominent. It is not possible to attest oracle correctness without exact paired question and graph files. Do not claim the edit alters only one graph fact until checked in JSON.
- `crossing-941-rw0f4b6ea5.png` vs its `-mirror.png`: two visually separated process routes are re-ordered vertically. This appears compatible with a **layout-invariance** experiment, subject to graph/answer parity checks. Both images retain inlet disconnection presentation.

**Required remediation:** pair-level image diff/bbox evidence, stable tags, same framing where possible, graph diff and oracle recomputation, and an exact per-pair question and expected answer. Reject paired tasks where layout introduces a new ambiguity.

### MEDIUM-08: no actual image-to-task correctness sign-off yet

The screenshots contain no visible question program or answer key. I can visually identify most symbols and process paths, but I cannot conclude that all 18 tasks, the reported 28 hard-negative pairs, or the nine question-family quotas are correctly image-grounded. `screen-shortcuts` returning zero flags is a helpful heuristic, not proof that text-only guessing is impossible.

**Required remediation:** add an `audit_questions.csv` or HTML review page with each image, **actual** question, computed reference answer, accepted-answer type, and highlighted *audit-only* supporting edge IDs/regions. The model-facing image remains clean. Test a sample of all nine families with positive/negative cases and each pair type. For the official evaluation, question/answer/trace never appear in the model input image.

### DOMAIN-09: not an engineering design approval

No licensed P&ID engineer has examined the process patterns, no clause-level ISO/ISA/PIP standards compliance audit was provided, and no process-safety calculation was requested. Several simplified motifs are acceptable educational graph diagrams but do not establish real plant plausibility. Keep `NOT FOR ENGINEERING USE` and `HUMAN_DOMAIN_REVIEW: PENDING`.

## Image-by-image visual assessment

`BLOCKED` means one or more conspicuous image flaws; `CONDITIONAL` means visually workable as a *simplified synthetic diagram* subject to the outstanding systematic issues; no row certifies engineering correctness.

| User-uploaded file | Visual assessment | Specific observation |
|---|---|---|
| `bypass-121.png` | BLOCKED | IN-121 disconnected visually; ordinary parallel bypass with readable valve tags |
| `bypass-471(1).png` | BLOCKED | IN-471 disconnected; near duplicate of other bypasses; used in counterfactual pair |
| `bypass-471-counterfactual.png` | BLOCKED | IN-471 disconnected; upper route removed; leftover junction dots on straight route |
| `bypass-551.png` | BLOCKED | IN-551 disconnected; same bypass presentation |
| `bypass-581.png` | BLOCKED | IN-581 disconnected; same bypass presentation |
| `crossing-381-rwc8605f39.png` | BLOCKED | Inlet disconnects; two separate lanes; task-specific crossing evidence not verifiable from filename alone |
| `crossing-441-rw6830ca7c.png` | BLOCKED | Inlet disconnects; packed branch labels and valves; open crossing marker needs close review |
| `crossing-941-rw0f4b6ea5.png` | BLOCKED | Inlet disconnects; separate lanes; layout pair source |
| `crossing-941-rw0f4b6ea5-mirror.png` | BLOCKED | Inlet disconnects; alternate lane order, likely same source semantics |
| `crossing-951-rw8a24cb6f.png` | BLOCKED | Inlet disconnects; two lanes with similarly shaped valves |
| `exchanger_bypass-151.png` | BLOCKED | Inlet disconnect; otherwise simple readable exchanger-bypass pattern |
| `exchanger_bypass-801.png` | BLOCKED | Inlet disconnect; close visual duplicate |
| `exchanger_bypass-841(1).png` | BLOCKED | Inlet disconnect; close visual duplicate |
| `measurement_control-211-rw4e0255ce.png` | BLOCKED | Junction and branch label overlaps; dense instrumentation and valve geometry |
| `measurement_control-371-rwc5bec7eb.png` | BLOCKED | `JW-RW003-00b` runs through/over process line; other crowded tags |
| `measurement_control-421-rw57f05f19.png` | BLOCKED | Congested valve/branch labels and signal routes |
| `split_merge-281.png` | BLOCKED | Inlet disconnect; clear two branches; simple pattern |
| `split_merge-611(1).png` | BLOCKED | Inlet disconnect; same fundamental topology |
| `transfer-691-rw0983826c.png` | CONDITIONAL | Reasonably readable simple vessel-control-valve-pump route; modest complexity |
| `transfer-861-rw28074812.png` | CONDITIONAL | Readable simple vessel-two-valve-pump route; modest complexity |

**Summary:** 18 of 20 samples have at least one **conspicuous visual concern** in this review (15 inlet-containing examples plus three measurement/control examples). Two transfer examples are conditionally legible. This is a *visual sample finding*, NOT a claim that 18 of 20 have wrong graph answers or that all generated benchmark tasks are invalid. Some issues may be consistent with the project's private diagram convention, but the rendered evidence needs to make that convention explicit.

## What I was able / unable to verify

**Verified by direct image inspection:** glyph/pipe gaps, label occlusions, relative density/whitespace, simple vs branched image patterns, visible counterfactual deletion and lane-order mirror.

**Corroborated by repository source:** INLET/OUTLET glyph bars drawn at left of component boxes in `render.py`, visually independent of logical port point placement; new quality classifier operates from saved SVG semantics and text/box geometry but cannot replace human visual judgment.

**Not verified:** precise graph reachability against the JSONL source tasks, validity of any reference answer, true process safety, industry standards compliance, actual VLM difficulty, actual runtime re-execution of tests or hidden holdout generalization. The repository's reported `144 passed`, `zero fatal`, and `zero shortcut flags` are *agent-recorded automated results*, not independent proof of these omitted properties.

## Acceptance checklist for the implementation agent

- [ ] Visible inlet and outlet terminal glyphs meet their intended process line, or explicitly depict a correct symbol per the adopted convention; no unexplained gap.
- [ ] A **displaced visible terminal marker** mutation fails validation even if the invisible port anchor remains intact.
- [ ] Long rewritten tags do not overlap unrelated lines, valves, junction dots or crossing markers on any accepted reviewed image.
- [ ] Final saved-image inspection detects text/line collisions at *actual raster evaluation size*, not only estimated SVG boxes.
- [ ] Every `crossing` question points to a truly visible and identifiable crossing with an explicit convention.
- [ ] Pair visual change and expected ground-truth relationship are reproducible from source records; minimal counterfactual pair avoids incidental layout change.
- [ ] Run visual review across all six seed patterns and each rewrite, including dense cases; produce real contact sheets and per-case diagnostics.
- [ ] Separate machine validation, AI visual review and accredited human/domain review statuses in reports.
- [ ] Keep offline generation/evaluation and zero paid calls as the default; maintain deterministic replay and the current passing regression suite.

**Final verdict:** `AI_VISUAL_REVIEW = COMPLETED_WITH_BLOCKERS`; `HUMAN_SIGNOFF = PENDING`; `DOMAIN_EXPERT_SIGNOFF = PENDING`; `LIVE_VLM_EVALUATION = NOT_STARTED`.

# Dense P&ID generation: proposed implementation

Status: proposed for approval. The private repository initially preserves the supplied implementation. This document does not claim that the changes below exist or that a model has been evaluated on them.

## Intended result

Generate deterministic, varied engineering schematics resembling the supplied reference in organization: compact equipment groups, several interacting piping branches, local instrumentation, utility services, and readable tags. Emit images, questions, independently executable answers, validation results, and reproducibility manifests through the existing pipeline.

The reference is a 360-by-253-pixel illustration, sufficient for composition guidance but insufficient to recover every label or connection reliably. Generate original vector diagrams and native-resolution PNGs; do not trace uncertain source pixels or make low resolution the definition of difficulty.

## Approach and tradeoffs

Recommended: extend the current typed graph, introduce a hierarchical module floorplanner, and synthesize question witnesses before adding surrounding equipment. This retains executable truth and the current validation boundary while addressing geometry and task construction together.

Alternative: base most generation on imported annotated drawings. This offers realistic spatial structure, but current imports lose through-crossing connectivity and lack direction, port circuits, and instrument semantics. Keep this as a separately validated reference and reconstruction lane.

Raster generative images cannot provide a dependable connectivity oracle, so they are unsuitable as the authoritative benchmark generator. They may supply visual references only.

## Proposed generation stages

1. Select the process architecture, module interfaces, target question program, answer class, and difficulty vector using separate deterministic random streams.
2. Instantiate typed process modules: separation column with condenser/reboiler/reflux loop; duty/standby pump group; exchanger station with independent process/utility circuits; valve bypass station; receiver/distribution headers. Add new component types only with explicit port contracts, rendering, validation, and tests. Begin with two architectures using existing types before broadening the vocabulary.
3. Build the question-supporting subgraph and alternative candidates. Make the intended route, loop, or intervention necessary to distinguish answers. Attach additional modules through compatible process or utility interfaces; never connect incompatible circuits just to increase density.

   After every attachment, recompute the answer, uniqueness where required, feasible route set, and constraint dependence on the completed graph. Surrounding modules must preserve the intended answer and evidence dependence unless explicitly recorded as a semantic counterfactual. Recheck those invariants after each intervention.
4. Compute module bounds from their actual equipment, annotations, and local routing needs. Place modules with variable sizes, preserving adjacency and equipment orientation. Compact the placement under label and port-clearance constraints. Candidate scoring combines occupied area, wire length, bends, reserved channel congestion, and annotation separation. Keep engineering-relevant blank areas; minimize large unused interior corridors.
5. Place labels and route inter-module headers, utility pipes, measurements, and control signals together. Keep transmitter/controller chains near their equipment except where the diagram deliberately depicts a remote connection. Preserve explicit junctions and distinct through-channels at crossings. Reuse the existing router behind a replaceable interface; compare alternatives only against concrete layout failures.
6. Render and run existing graph, oracle, geometry, image, visual-quality, and raster gates. Add exact checks for any new symbols or semantics. Reject unanswerable artifacts and record causes; never relax gates to increase yield. Preserve saved-byte verification.
7. Export answer-free requests and private oracle packages separately. Version the grammar, layout, question templates, and difficulty policy independently.

## Variations that should change real structure

Vary architecture, module count, branch/rejoin placement, valid bypasses, local instrument associations, nozzle positions, and compatible module orientation. Keep shared headers and feedback connections explicit. Renaming tags, mirroring, and changing line style are additional matched appearance controls, not new topologies.

Create alternate floorplans for the same graph and small semantic edits for the same floorplan. Split all derivatives of a source architecture/seed together when evaluating generalization.

## Question generation

Reuse and extend existing executable programs rather than replacing them with language-model-generated answer keys. Start with constrained route existence, ordered route equipment, equipment on every route, and route-to-measurement-to-controller-to-valve composition. Keep port-aware queries for equipment with multiple circuits.

For each accepted question retain its witness, competing candidates, typed query, completeness status, and evidence-dependence checks. Remove constraints individually and inspect the resulting feasible route set as well as the scalar answer. An unchanged Boolean answer alone does not always make a constraint useless; require meaningful route-set restriction or a matched intervention that changes the answer. Drop empty or misleading complexity claims.

Harder examples should require choosing between plausible alternatives across several regions. Favor answer-changing one-edge edits, same-type candidate valves, and misleading-but-valid nearby loops. Distractors must remain legible and semantically coherent. Counted equipment, decorative lines, and long prose do not by themselves establish difficulty.

Match quotas by program, answer class, architecture, and difficulty band. Report unmet quotas explicitly instead of silently replacing a requested hard program with an easier family.

## Difficulty controls

Record separate axes: visible components; local label/line congestion at model input scale; number of relevant branch decisions; competing answers; required instrument steps; crossing/junction discrimination; constraint dependence; evidence span; and route/cut complexity where supported. Use construction bands as targets, then calibrate empirical difficulty independently.

Begin with separation/reflux and pump–exchanger distribution architectures, three construction bands, and three independent seeds per cell: 18 accepted images. This is a visual acceptance sample, not a statistical model comparison. Show native-resolution examples and the same examples at actual inference resolution, with paired questions, before calling the new generator successful. Keep imported-seed reconstruction separate so it does not block native generation.

## Correctness and ambiguity limits

Typed connectivity and executable route answers are supported mathematical targets. Physical operating flow, pressures, thermal balances, and valve isolation require explicit new state/quantity models and independent solvers before corresponding questions are allowed. All-route and route-count questions must define their finite path semantics and fail closed on incomplete enumeration.

Before introducing cyclic reflux modules, define each program's allowed revisits, direction, and port/circuit transitions. Component-level reachability cannot silently replace port-aware circuit traversal. Configure finite candidate, routing-repair, and oracle-state budgets; record explicit exhausted-budget rejections. A run that cannot fill a cell reports that deficit rather than retrying indefinitely or silently lowering difficulty.

Reconstruct through-crossing continuity in imported seeds from incident geometry, keeping independent channels. Test source-versus-derived connectivity and uncertainty; never indiscriminately join or delete all crossing incidences. Annotation-graph tasks remain separate from process-semantic tasks until their required annotations exist.

## Verification and acceptance

Preserve deterministic replay; test new typed boundaries and independent negative/metamorphic cases. Require correct exchanger circuit separation, no accidental junctions, visible endpoints, non-overlapping answer-critical labels, and agreement between saved images and declared geometry under the implemented checks. Independently recompute all new program answers.

Evaluate layout improvement against frozen matched graphs, reporting interior occupancy, route length/bends, label clearance, minimum rendered text size, and rejection causes at fixed raster dimensions and font settings. No universal density threshold is claimed; use a baseline probe and native inspection to set versioned acceptance limits before selecting final gallery examples. Have a reviewer inspect the first compact gallery for readability and semantic ambiguity.

For model calibration, keep image-question, question-only, neutral graph-question, and high-resolution/tiling diagnostics separate. Freeze the holdout before final inference; do not select the reported test set by GPT failures. Record exact model/request/image hashes, coverage, format failures, provider errors, and paired correctness. Paid inference requires explicit budget authorization; available credentials do not authorize spending.

## Delivery sequence

1. Private source import and this proposal, with provenance and no credentials.
2. Regression cases for layout corridors, importer fragmentation, and weak question constraints.
3. Variable-size module layout plus two compact process architectures.
4. Question-supporting synthesis, dependence checks, and explicit quotas.
5. Validated multi-seed gallery and local correctness report.
6. Approved inference calibration followed by a frozen held-out evaluation.

Each implementation increment should use a focused branch and pull request, include its actual verification evidence, and merge into the new private repository after checks and review. The user's instruction authorizes commits and merges in this new repository. Preserve the original extracted folder and frozen source experiment artifacts.

## Open decision

Approval of the recommended typed-module approach and this design is pending. No empirical promise that GPT will fail follows from construction complexity; the deliverable is a controllable, correct benchmark that can measure where failures occur.

# Nested serial/parallel composition slice

This evidence package records the first end-to-end use of a recursive composition tree in `diagnostic_v3`. The tree is compiled into the existing typed graph schema, receives deterministic diagnostic tag assignment, then uses the existing route question, renderer, validators and saved-run verifier.

## Reproduction

```bash
uv run pidfactory generate \
  --config examples/nested_composition.yaml \
  --out runs/nested_composition_slice_release
uv run pidfactory validate --run runs/nested_composition_slice_release
```

The run was generated from the tested working tree on `feature/m18-compositional-grammar` immediately before its implementation commit. The manifest records generator/runtime versions, seed, configuration, graph hashes and SVG/PNG hashes; the commit SHA is reported separately. Rerun the command from that commit to replay the run.

## Constructed structure

- Composition: shared feed → outer two-way parallel → shared downstream valve.
- One outer branch is a serial pump/valve route.
- The other outer branch contains a required exchanger followed by a nested two-way parallel.
- The nested branches are pump/vessel and valve/exchanger.
- Achieved branch nesting depth: 2.
- Achieved inlet-to-outlet route count: 3.
- Route edge counts in the graph projection: 7, 10 and 10.
- Components per image: 11 (including inlet and outlet).
- Explicit tee/merge junctions: 4.
- The two accepted graphs are one typed topology class with independent randomized tags. This is one structural demonstration, not evidence of broad topology diversity.

## Generated questions

The same executable operation is applied to both diagrams. The two selector entities differ because the displayed tags and graph identities are independently randomized.

1. **Question:** Is there a directed process-piping route from `IN-1630` to `OUT-5124` that passes through `E-3056` and avoids `XV-5200`?<br>
   **Reference answer:** `false`. The selected exclusion is on the shared downstream route, so every inlet-to-outlet route passes through it.

2. **Question:** Is there a directed process-piping route from `IN-3667` to `OUT-8766` that passes through `E-3435` and avoids `XV-4955`?<br>
   **Reference answer:** `true`. A nested alternative includes the required exchanger and excludes the selected branch-specific valve.

Answers were recomputed by the registered oracle, which cross-checks bounded route enumeration against a separate constrained graph search. The unit test also checks both values against explicit enumerated route sets.

## Generated images

The full-resolution PNGs were opened and visually inspected in this session. They show readable labels, visible direction arrows, shared upstream/downstream equipment and distinct upper/middle/lower alternatives. The top portion of each canvas has substantial whitespace; this is a layout-quality limitation to address in a later layout slice. This visual inspection is not independent human answerability review.

- [Diagram 1 PNG](run_release/diagrams/nested_network-2127.png)
- [Diagram 1 SVG](run_release/diagrams/nested_network-2127.svg)
- [Diagram 2 PNG](run_release/diagrams/nested_network-3936.png)
- [Diagram 2 SVG](run_release/diagrams/nested_network-3936.svg)
- [Contact sheet](contact_sheet_release.png)
- [Tasks and reference answers](run_release/tasks.jsonl)
- [Generation manifest](run_release/manifest.json)
- [Typed graphs](run_release/graphs/)
- [Per-task validation reports](run_release/validations/)

## Validation and results

- Generation: 2 accepted / 2 attempts; no rejected candidates.
- Boolean distribution: 1 true / 1 false.
- Saved-run verification: passed for 2 tasks and 0 pair variants after generation and after copying into this evidence package.
- Manifest visual quality summary: 0 fatal violations across 2 images; 0 label-conflict count; 0 hard routing conflicts.
- Targeted tests: 26 passed across advanced-oracle and expanded-grammar modules.
- Ruff: passed for all `src` and `tests` files.
- Mypy: passed for all 42 source files.
- Native-resolution image inspection: completed by the implementation agent; independent review is pending.

The non-slow suite passed: 206 passed, 21 deselected in 402.68s. The focused modules passed: 26 passed. No model inference or independent reviewer response is included.

## Limits and next work

- `nested_diagnostic_tree()` is one constructive production. The `Equipment`, `Serial`, `Parallel`, route-count/depth helpers and `compile_process_network()` are reusable, but the generator does not yet synthesize arbitrary user contracts or expose all target dimensions through configuration.
- The two tasks are tag-randomized instances of the same topology; they do not establish structural diversity or a counterfactual pair.
- The false example's excluded valve is on the shared route, making the relevant all-routes fact visible in the structure. Harder false cases with plausible alternatives remain future work.
- Automated rendering validation and visual inspection do not substitute for blind independent image-only review.
- Dense scalable layout, crossing-dependent route questions, multiple instrumentation chains, distractor ladders, three-axis question difficulty, cloud inference and model results remain unimplemented or unverified in this slice.
- The diagrams are synthetic schematic examples and make no industrial standards or physical-process claims.

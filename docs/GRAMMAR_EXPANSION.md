# M18 grammar expansion

`legacy_v1` remains the default and pins the original six motifs and five
rewrite operators. `expanded_v2` opts into two additional motifs and the
`insert_equipment_stage` rewrite. Expanded structures remain synthetic graph
fixtures, not approved plant arrangements.

## Added productions

| Production | Structure | Explicit assumptions |
| --- | --- | --- |
| `multi_stage` | Inlet → vessel → pump → vessel → single-circuit exchanger → outlet | Route topology only; no process conditions, equipment sizing, duty, or operating state. |
| `parallel_equipment` | Explicit split and merge around a two-stage exchanger/vessel branch and a pump branch | Both routes are depicted; no split fraction, balancing, or pump duty. |
| `insert_equipment_stage` | Replaces one compatible component-to-component process edge with two typed edges through a vessel or simplified exchanger | Stable IDs and rewrite record; downstream layout hints move to provide a rendering slot. No equipment suitability claim. |

Legacy pattern and operator lists are constants in `domain/patterns.py` and
`domain/rewrites.py`. `GeneratorConfig(grammar_profile="expanded_v2")` or a
config file such as `examples/expanded_v2.yaml` opts in. Run it with
`uv run pidfactory generate --config examples/expanded_v2.yaml --out runs/expanded_v2`.
Explicit custom pattern and operator lists are retained. Graph composition stores the selected grammar
profile in metadata and rejects an expanded pattern/operator in `legacy_v1`.

## Graph-only comparison

Reproduce with:

```powershell
uv run python scripts/grammar_diversity_experiment.py --count 32 --out docs/evidence/m18_graph_diversity.json
```

The experiment samples 32 graphs per profile using deterministic candidate
indices and the same rewrite depth (2) for both profiles, then validates the
semantic graph before classifying topology. It does not render candidates or
generate benchmark tasks. In this run:

| Measure | `legacy_v1` | `expanded_v2` |
| --- | ---: | ---: |
| Graphs requested / accepted | 32 / 32 | 32 / 32 |
| Exact typed-topology classes | 18 | 22 |
| Component count range | 4–9 | 4–9 |
| Longest simple process-path length range (edges) | 3–7 | 3–9 |
| Graphs with explicit junctions | 22 | 24 |

Five typed topologies occur in both sampled splits. These are small, profile-
and-seed-specific structural measurements, not a disjoint train/test holdout or
evidence of model generalization. Rejection reasons, topology class membership,
rewrite counts and per-graph path lengths are in the JSON artifact. Graph-valid
samples here are not counted as benchmark tasks.

All 64 composed graphs passed graph validation; neither profile had a
composition error. The recorded `rewrite_rejection_attempts` are normal
precondition/capacity failures while trying optional operators (for example,
no free control endpoint). They are not rejected graphs. The JSON keeps these
categories separate from `graph_validation_failures` and `composition_errors`.

## New question operation

The opt-in `expanded_v2` PATH family may ask for the number of process-pipe
segments on the shortest depicted directed route. `shortest_process_route_length`
uses graph search and an independent breadth-first implementation to confirm
the result; evidence includes the selected route's nodes and edges. It counts
drawn segments, not physical distance or actual flow. The expanded BRANCH
family may also compare pipe-segment counts on two unambiguous routes between a
tee and merge. It requires exactly two simple routes of unequal length, each
with a distinct equipment marker; the oracle rejects ambiguous inputs. Legacy
question selection remains unchanged.

Path multiplicity in structural complexity now records whether its 32-path cap
was reached. Longest simple path enumeration is capped at 10,000 search states;
`longest_path_truncated` prevents a partial value from being presented as exact.
These metrics describe graph structure, not human or model difficulty.

## Rendered evidence

Reproduce the three representative images and six-layer validation report with:

```powershell
uv run python scripts/render_expanded_examples.py
```

The current examples are in `docs/evidence/m18_rendered_examples/`:

- `multi_stage.png` / `.svg`
- `parallel_equipment.png` / `.svg`
- `multi_stage_with_inserted_stage.png` / `.svg`
- `validation.json`

The branch-comparison task can be exercised through the complete task pipeline:

```powershell
uv run pidfactory generate --config examples/expanded_v2_branches.yaml --count 1 --out runs/m18_branch_smoke
uv run pidfactory validate --run runs/m18_branch_smoke
```

All three sampled artifacts passed graph, oracle, geometry, image, visual-quality
and raster checks. They were visually inspected after rendering. That is a
three-example spot check, not a full visual review of the expanded profile.

## Limits and next checks

Both motifs use existing component glyphs and port roles. There is no new
equipment-specific nozzle model, exchanger stream model, line specification,
valve state, process calculation, or control behavior. The new question covers
one additional PATH reasoning operation; broader branch comparison question
templates and real VLM difficulty calibration remain future work. Full suite,
large benchmark generation, independent human review, domain-expert review and
real-model evaluation were not run for M18.

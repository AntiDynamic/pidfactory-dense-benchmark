# Diagram and task generation

[Documentation](README.md) · [Architecture](../ARCHITECTURE.md)

Generation starts from a structured process pattern. A bounded grammar composes or rewrites the graph, assigns tags and ports, chooses a compatible question program, lays out the diagram and validates the saved result. An infeasible candidate is rejected rather than silently simplified into an accepted task.

## Profiles

| Grammar | Configuration | Purpose |
| --- | --- | --- |
| legacy_v1 | [config.yaml](../examples/config.yaml) | Baseline motifs and bounded rewrites |
| expanded_v2 | [expanded_v2.yaml](../examples/expanded_v2.yaml) | Expanded patterns and compositions |
| diagnostic_v3 | [diagnostic_v3.yaml](../examples/diagnostic_v3.yaml) | Operation-targeted diagnostic questions |
| industrial_dense_v1 | [industrial_dense_v1.yaml](../examples/industrial_dense_v1.yaml) | Regional process networks and port-aware instrumentation |
| industrial_dense_v2 | [industrial_dense_v2.yaml](../examples/industrial_dense_v2.yaml) | Structural variations of regional networks |
| industrial_dense_v3 | [industrial_dense_v3.yaml](../examples/industrial_dense_v3.yaml) | Industrial CAD-style configuration |

The profile defines admissible patterns and operations; its presence does not guarantee a particular seed or requested batch will be feasible. The finite attempt budget and validation gates apply to each profile.

The hosted Studio puts `industrial_dense_v3` first. Its judge presets disable
optional layout-pair generation so a failed auxiliary pair cannot discard a
valid main image; full saved-artifact validation still applies to every accepted
task. Research configs keep pair generation enabled by default. Industrial
instrument questions filter directed routes by required and excluded equipment,
then trace a vessel measurement through a controller to a control valve.
Candidates are ranked by qualifying route alternatives, plausible valve
candidates, and route length before a seeded tie-break. Several equivalent
prompt phrasings vary by seed while the executable oracle and answer stay fixed.

## Configuration

The [GeneratorConfig](../src/pidfactory/config.py) schema accepts YAML, JSON and TOML. Important fields include:

| Field | Meaning |
| --- | --- |
| seed, count, max_attempts | Reproducible sampling, requested accepted count and attempt limit |
| grammar_profile, patterns | Allowed graph grammar and motifs |
| families, target_capabilities, target_programs | Question selection constraints |
| rewrite_steps_min, rewrite_steps_max, rewrite_operators | Bounds and permitted transformations |
| max_components, target_path_lengths | Structural limits and targeted route depths |
| image_width, image_height, svg_width, svg_height, font_size | Drawing and raster settings |
| image_profile, debug_overlays | Rendering and inspection modes |
| balance_families | Schedule a quota across question families |
| generate_layout_pairs | Add answer-preserving layout variants alongside main tasks |

The renderer offers `benchmark_clean`, `industrial_cad` and `audit_preview` profiles. Audit overlays are for inspection, not model-facing inputs. Choose a benchmark profile and freeze it for comparable evaluation.

## Controlled variation

- Layout variants change drawing positions while preserving the answer.
- Topology counterfactuals modify a declared graph relationship and require an appropriate answer change.
- Direction, signal assignment and evidence masking experiments use separately constructed intervention families.
- Structural diversity is measured using typed graph isomorphism, not tag or pixel differences.

Question-family quotas are not a guarantee of balanced answer classes, difficulty or topology-disjoint splits. Structural difficulty metrics are proxies, not a human-calibrated scale. Audit those properties separately before freezing a dataset.

## Generate a run

```sh
uv run pidfactory generate --config examples/expanded_v2.yaml --seed 42 --count 30 --out runs/expanded
uv run pidfactory validate --run runs/expanded
uv run pidfactory analyze-diversity --run runs/expanded
uv run pidfactory screen-shortcuts --run runs/expanded
```

The requested count is an acceptance target. If the attempt budget is exhausted, inspect the recorded reasons rather than weakening visual checks. See the [user guide](USAGE.md), [validation protocol](../VALIDATION.md) and [grammar research](GRAMMAR_EXPANSION.md).

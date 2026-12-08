# Shortcut-resistant generation examples

These fresh, validated runs were produced after adding deterministic, type-preserving tag suffix assignment to `diagnostic_v3`.

| Bundle | Contents |
| --- | --- |
| [randomized_capability_showcase](randomized_capability_showcase/) | 12 renderer images and question/answer records across crossing, route length, constrained reachability, and instrumentation. |
| [fixed_operation_depth_ladder](fixed_operation_depth_ladder/) | Four shortest-route-length questions at exact depths 2, 4, 6, and 8. The operation and response type are fixed across rungs. |
| [randomized_ordered_route](randomized_ordered_route/) | Four ordered-equipment questions at fixed depth 6, with suffixes independent of route order. |
| [answer_changing_counterfactual_pairs](answer_changing_counterfactual_pairs/) | Two identical-question pairs where removing the bypass changes the answer from true to false. |

Each bundle contains its run manifest, source configuration snapshot, task records, graph files, rendered images, pair records, and validation evidence. All four runs passed `pidfactory validate` before curation. `SHORTCUT_AUDIT.md` records the simple identifier heuristics audited and their measured results.

These are development examples. The images are synthetic educational schematics; independent blind review and model evaluation have not been performed.

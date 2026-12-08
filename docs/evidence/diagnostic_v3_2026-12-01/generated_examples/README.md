# Diagnostic generation examples — 2026-12-01

These files are curated copies of local PIDFactory runs. The PNG and SVG files were rendered by the repository from typed semantic graphs; no image-generation model created the diagrams. The capability labels describe the AI capability each task is designed to probe. No VLM inference was run for these examples.

Every run below passed `uv run pidfactory validate --run <directory>` before it was copied here. Each directory retains its manifest, task and pair records, validation reports, graphs, diagrams, and other generated run metadata.

| Run | Purpose | Result |
| --- | --- | --- |
| [capability_showcase](capability_showcase/) | Twelve images: crossing/junction discrimination, multi-hop route length, constrained reachability, and instrument/control tracing; three tasks per target. | 12 accepted / 14 attempts; 12 distinct graphs; 7 patterns; 9 typed topology classes; 5 layout variants. |
| [path_depth_ladder](path_depth_ladder/) | Constructive path-length targets of 2, 4, 6, and 8 directed process edges. | 4 accepted / 4 attempts; achieved lengths match requested lengths. Operations vary across rungs, so this is not a fully isolated experiment. |
| [required_avoiding](required_avoiding/) | Reachability requiring one component while avoiding another; includes true and false answers. | 2 accepted / 2 attempts; both answers represented. |
| [all_routes_shared_parallel](all_routes_shared_parallel/) | Component-on-every-route reasoning across split/merge and shared-parallel structures. | 2 accepted / 3 attempts; one layout-infeasible candidate rejected; positive and negative answers represented. |
| [unique_route_count](unique_route_count/) | Count a specified equipment type along a unique directed route. | 2 accepted / 2 attempts. |
| [ordered_route](ordered_route/) | Return ordered equipment tags along a unique directed route. | 1 accepted / 1 attempt. |

The showcase Boolean counts are not perfectly balanced at this small sample size: crossing has 1 true and 2 false; bypass reachability has 1 true and 2 false. Both answer classes are present. These examples are a development showcase, not a frozen or independently reviewed benchmark.

The diagrams are synthetic educational schematics, not certified industrial P&IDs. Native-resolution images should be reviewed before using the tasks for external evaluation.

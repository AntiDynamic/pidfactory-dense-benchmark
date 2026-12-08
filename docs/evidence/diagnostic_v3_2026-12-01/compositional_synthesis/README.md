# Constructive composition and multi-constraint route example

This evidence is separate from historical M14/M19 records. It demonstrates the seeded nested production and an executable multi-constraint question on its saved image. The generator and renderer produced the PNG/SVG; no image-generation model was used.

## Reproduction

From the repository root:

```bash
uv run pidfactory generate --config examples/nested_composition_rendering_check.yaml --out runs/nested_composition_variable_replay
uv run pidfactory validate --run runs/nested_composition_variable_replay
```

Configuration: `examples/nested_composition_rendering_check.yaml`, seed `31012`, one accepted task, one attempt. The composition production is `nested_serial_parallel_v2`. A second generation under the same source/config produced byte-identical graph, SVG and PNG hashes.

## Achieved graph

- 13 process/equipment components, 4 junctions, 18 directed process connections.
- Three directed inlet-to-outlet alternatives and branch-nesting depth 2.
- The generated tree varies branch ordering, optional branch equipment and equipment-type assignment from the seeded construction stream; it retains role anchors needed by existing questions.
- PNG: [nested_network-2127.png](diagrams/nested_network-2127.png); SVG: [nested_network-2127.svg](diagrams/nested_network-2127.svg).
- Mirrored layout: [nested_network-2127-mirror.png](pairs/nested_network-2127-mirror.png).

## Stronger question on the same image

Does any directed process-piping route from `IN-1630` to `OUT-7621` pass through `E-5192` while avoiding `V-3056` and `XV-8524`? Reference answer: **No**.

The bounded route certificate records all three directed alternatives. Two contain the required exchanger; one is blocked by the first exclusion and the other by the second. The third route does not contain the required exchanger. Removing either exclusion independently changes the answer to **Yes**. The oracle enumerates routes and cross-checks a separate stateful DFS implementation. See `supplemental_questions.json`.

The base pipeline question is preserved in `tasks.jsonl`. `review/` contains only the image and hardest supplemental question, while the answer-bearing route certificate is stored separately. `route_count_ladder.json` adds three exact-count questions to the same image: require E-5192 (2 routes), then also avoid V-3056 (1 route), then additionally avoid XV-8524 (0 routes). The operation, image and response type stay fixed while constraints increase.

## Validation and limits

Saved-run validation passed for one main image and one layout pair. Native-resolution inspection found all labels, arrows, branches and endpoints visible and within the image frame. This is one generated topology family, not a broad benchmark or independent human review. Blind reviewer responses remain pending.

SHA-256:

- PNG: `afda5e27e7ce8eea781c31e13e6b33378b16c0bf34ca50580e612fd10cca23de`
- SVG: `b9ff4bf33751732c9dbed5aec64479ed4f1549a2010ab32c785497eab34633d6`
- Graph JSON: `f4903a9b0bb8f977e26782e32466b61c5838c6b93db8641158c643d4536b96fa`

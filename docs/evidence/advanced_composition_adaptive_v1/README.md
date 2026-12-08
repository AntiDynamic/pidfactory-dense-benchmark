# Adaptive-canvas advanced composition evidence

This generated slice derives PNG height from each graph’s expanded logical canvas. The earlier fixed 1,200-pixel raster height clipped some layouts after adaptive layout planning had expanded them. This run preserves the planned aspect ratio and retains all validation gates.

## Results

- Seeded composition requests: 3; accepted: 2; rejected after construction or validation: 1.
- Untyped topology classes among accepted examples: 2.
- Each accepted graph has 20 equipment, 22 components, 37 connections, 10 junctions, and nesting depth 3.
- Exact directed route counts: 9 and 8. Each graph declares one unconnected crossing.
- Each image supports a same-image question ladder: a three-predicate negative followed by three positive controls that relax constraints.
- The accepted artifacts passed graph, image, route-oracle, SVG reconstruction, raster corroboration, and visual-quality checks listed in `manifest.json`.
- One requested route-count-12 candidate failed final geometry validation and remains recorded with its rejection reason.

## Generated networks

### network-01

Seed 701; 20 equipment; 9 routes; nesting depth 3; raster 5000 × 1897.

- [Native-resolution PNG](diagrams/network-01.png)
- [SVG](diagrams/network-01.svg)
- [Semantic graph](graphs/network-01.json)
- [Question q1](questions/network-01-q1.json) — `FALSE`
- [Question q2](questions/network-01-q2.json) — `TRUE`
- [Question q3](questions/network-01-q3.json) — `TRUE`
- [Question q4](questions/network-01-q4.json) — `TRUE`

### network-03

Seed 703; 20 equipment; 8 routes; nesting depth 3; raster 5000 × 1909.

- [Native-resolution PNG](diagrams/network-03.png)
- [SVG](diagrams/network-03.svg)
- [Semantic graph](graphs/network-03.json)
- [Question q1](questions/network-03-q1.json) — `FALSE`
- [Question q2](questions/network-03-q2.json) — `TRUE`
- [Question q3](questions/network-03-q3.json) — `TRUE`
- [Question q4](questions/network-03-q4.json) — `TRUE`

## Limitations

This fixes clipping for the accepted cases; it does not yet provide a compact layout. Both canvases remain wide, so multimodal processors may reduce fine visual details. The current PNG raster check corroborates the planned SVG geometry and is not a standalone PNG-to-graph reconstruction. The requested 12-route case was rejected; synthesis does not yet satisfy all route-count targets at this equipment budget.

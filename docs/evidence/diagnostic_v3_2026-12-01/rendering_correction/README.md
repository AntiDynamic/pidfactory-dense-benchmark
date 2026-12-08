# Nested composition rendering correction

This run is a corrected, separately generated artifact. The historical files in
`nested_composition_slice/run_release/` remain unchanged and serve as the
regression source.

## Reproduction

Configuration: `examples/nested_composition_rendering_check.yaml`. It uses
`diagnostic_v3`, SVG dimensions 2700 × 1500, raster dimensions 2600 × 1450,
font size 16, and seed 31012.

```bash
uv run pidfactory generate --config examples/nested_composition_rendering_check.yaml --out runs/nested_composition_rendering_check
uv run pidfactory validate --run runs/nested_composition_rendering_check
uv run pidfactory validate --run docs/evidence/diagnostic_v3_2026-12-01/rendering_correction
```

The regular tracked example retains its two-task target. The rendering-check
config accepted one task in one attempt.
Saved-run validation passed for one main task and one layout-pair variant.

## Visual inspection

- [Main PNG](diagrams/nested_network-2127.png)
- [Mirrored PNG](pairs/nested_network-2127-mirror.png)
- [Main SVG](diagrams/nested_network-2127.svg)
- [Semantic graph](graphs/nested_network-2127.json)
- [Task and answer records](tasks.jsonl)
- [Saved validation report](validation_report.json)

Both PNGs were opened at native resolution. The inlet and outlet labels and
boundary symbols are in-frame; the final outlet route no longer loops through
unrelated connections. The network is centered in the sheet. This is owner-side
visual inspection, not independent reviewer signoff.

## Preserved defect evidence

The original stored report recorded zero raw intersections and zero fatal
violations for `nested_network-2127`. The new negative regression reloads the
original serialized SVG and graph, then verifies that final-SVG inspection
detects contacts involving L003/L016 at (1188, 720) or (1894, 1000), and L006/L016
at (1790, 1000). The archived files themselves are not modified.

The corrected image is readable at the included raster dimensions. Generation
with the previous, narrower 2200 × 1500 raster aspect was correctly rejected
because framing clipped the inlet/outlet label evidence and made those labels
too small; this is recorded as a configuration constraint, not hidden by
weakening image validation.

## Limits

The generated question in this focused run is still the existing shared-valve
avoidance task. It does not demonstrate the harder route-set reasoning requested
for the next synthesis milestone. No independent human/domain review or model
inference was performed.

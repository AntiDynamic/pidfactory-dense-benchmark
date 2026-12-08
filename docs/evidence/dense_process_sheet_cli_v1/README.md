# Dense process-sheet generator example

This is one actual run of PIDFactory's standard `generate` command using the
`dense_process_sheet` pattern. The saved run is validated by `pidfactory
validate`; it is not a hand-drawn mock or an AI-generated background image.

![Generated three-train process sheet](diagrams/dense_process_sheet-6215.png)

## Generated question

> On a directed process route from IN-2027 to OUT-5957 that passes through
> CV-8028 and avoids V-2958, V-6503, which control valve is connected through
> the measurement and control-signal lines to the vessel on that route?

Reference answer: **CV-4488**, computed by the executable
`route_instrument_control_valve_v2` oracle. This is an oracle answer, not a
model response.

The drawing has 33 components, 48 typed connections, eight junctions, three
process trains and six directed process routes. Each train contains a pump,
measured vessel, two exchanger/valve alternatives and two downstream control
valves. Three separate transmitter/controller chains connect the measurement
and control relationships. The route constraints identify one train; the
visible measurement and signal lines then identify its controlled valve.

## Reproduce

From the repository root:

```sh
uv run pidfactory generate --config examples/dense_process_sheet.yaml --out runs/dense-process-sheet
uv run pidfactory validate --run runs/dense-process-sheet
```

The saved manifest records the actual seed, configuration, artifact hashes and
validation results. The standard generator also emits a layout-pair variant.
The symbols and line conventions are project-owned simplified educational
glyphs; this is not an ISO/ISA/DEXPI-conformant plant design.

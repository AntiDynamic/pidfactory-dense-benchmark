# Competing instrumentation generation v1

Three independently seeded instances contain two directed process alternatives, two measured vessels, two transmitters, two controllers and two control valves. Each generated question first selects a process route by requiring one vessel and excluding the other, then traces its measurement link and typed controller signal chain to the associated control valve. The answer is computed by the executable `route_instrument_control_valve` oracle.

Each PNG/SVG passed graph, oracle, geometry, image, visual-quality and raster validation. Serialized SVG process relationships were independently reconstructed and matched. The current independent parser does not reconstruct measurement/control edges, so this showcase does not claim independent pixel-to-instrument-graph verification; those edges receive typed graph validation plus visual geometry and raster corroboration. The three samples are seeded instances of one topology class, not three independent topology classes. Human review is pending.

Rebuild with `uv run python scripts/build_competing_instrumentation_evidence.py`. The script refuses to overwrite an existing evidence directory.

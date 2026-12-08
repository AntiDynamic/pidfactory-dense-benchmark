# diagnostic_v3 P0 follow-up audit

Date: 2026-12-01

## Correction to the initial visual finding

The initial report identified `runs/diagnostic_pilot_capability_gated_20261201/diagrams/multi_stage-5487-rw24a25cfb.png` as having overlapping labels. That was an incorrect visual interpretation. The exact 1600 × 1000 PNG was re-opened at native resolution; its saved `visual_quality` record has no violations (`classified_fatal_count: 0`, `classified_warning_count: 0`, `violations: []`). The file SHA-256 is `7f902865d5860c5510f110b4c02cf07b819162c0ab565749751709105694bdf0`. Do not describe this image as a confirmed collision. It remains an internal visual inspection, not an independent readability review.

The geometry text estimator used DejaVu Sans metrics, but this host resolved that font request to Liberation Sans (`fc-match 'DejaVu Sans:style=Bold'`). On inspected tags, the estimated widths were larger than the local Cairo text advances (e.g. 113.96 vs 95 and 119.51 vs 96.2 SVG units). This does not establish correctness on every platform or font fallback; it does explain why the suspected collision was not reproduced here. No false pre-fix regression test was created for this image.

## Confirmed raster-audit omission and repair

A separate defect was reproduced: `audit_raster_text_routes()` rasterized route strokes but did not include SVG direction-arrow polygons in its collision mask. A mutation that moved a label over an unrelated arrowhead therefore returned `ok=True` before the fix. The audit now parses `data-role="arrow"` polygons from the saved SVG, rasterizes them into a separate mask, and checks label pixels against both route and arrow pixels. Keeping the arrow mask separate ensures the owner-contact exemption for a label's own pipe does not erase an arrowhead collision.

Regression evidence:

- Before fix: `test_label_moved_onto_direction_arrow_is_detected` failed because the audit incorrectly returned `ok=True`.
- After fix: `uv run pytest -q tests/negative/test_raster_collisions.py` — 3 passed.
- `uv run mypy src` — 41 source files passed at the time of the focused raster fix.
- `uv run ruff check src/pidfactory/raster_audit.py tests/negative/test_raster_collisions.py` — passed.
- A copied run at `runs/diagnostic_pilot_arrow_audit_20261201/` validated 12 tasks and 6 pair variants from saved artifacts. The source run was not modified.

This repair detects one previously omitted collision class. It does not prove universal readability or replace native-resolution inspection.

## Crossing generation defects found and fixed

The first generated false crossing could not pass oracle evidence validation because its crossing marker appeared in `OracleResult.component_ids`, while the task declared no matching evidence ID and the validator allowed only components/junctions. The false crossing task now declares its marker, and graph/oracle validation recognizes IDs in graph metadata `crossing_ids`.

The crossing route was also being discarded: a declared waypoint ran through the outlet symbol, then the router preferred a straight route because the missing-crossing penalty was too small. The waypoint now avoids the symbol and the route score strongly prioritizes declared crossing geometry. Crossing-targeted generation uses zero rewrites because the current rewrite set can invalidate the intended crossing.

Regression evidence includes `test_crossing_and_junction_cases_are_constructible_and_oracle_verified` and `test_crossing_question_honors_requested_boolean_class`. The saved pilot `runs/diagnostic_pilot_crossing_fix_20261201/` accepted 12 tasks in 50 attempts and passed saved-byte validation for 12 tasks / 6 pair variants. It included one false and one true crossing question with matched neutral wording. Native PNGs at 1600 × 1000 were internally inspected. It is a development pilot, not an independently reviewed benchmark.

## Operation-level capability targeting

The first routing layer selected compatible pattern and question families but could still return an operation that did not implement the requested capability (for example, a path existence Boolean under the multi-hop label). `generate_question()` now accepts an allowlist of oracle program IDs, and `tasks.py` passes the requested capability's program set. Capability labels for PATH add `multi_hop_connectivity` only for the shortest-route-length oracle; branch comparison adds compositional logic, while branch degree does not.

Focused checks after this change:

- `uv run ruff check src/pidfactory/oracle.py src/pidfactory/tasks.py src/pidfactory/capabilities.py tests/unit/test_capabilities.py` — passed.
- `uv run mypy src` — passed for 41 source files.
- Capability and crossing focused tests — 8 passed.

The generator remains motif-first with capability pattern selection and bounded rejection. This is a tighter routing contract, not yet constructive capability-first graph synthesis. The next pilot records operation-specific rejection rather than claiming that the architecture is complete.

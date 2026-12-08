# Research v4 saved-SVG reconstruction audit

This report runs the current SVG-only typed relationship reconstructor on the
96 saved diagrams in `research_v4_common_development_20261203`. The reconstructor
receives only each serialized SVG. After reconstruction, the saved graph is
loaded as an audit comparator to calculate exact relationship agreement.

## Result

- 96 task records audited.
- 61/96 complete exact typed-graph reconstructions (63.5%).
- Instrument and control questions: 10/21 exact; 11/21 partial.
- Exact counts are task coverage, not independent graph-family estimates.
- This audit does not recompute question answers and does not parse PNG pixels.

Most common incomplete condition is process arrowhead association: 34 tasks
report that visible solid process lines and arrowheads do not pair one-to-one.
Other records show unresolved line endpoints or ambiguous label-to-symbol
association. The full per-task record includes actual image/SVG references,
expected and recovered visible relationships, missing/extra edges and parser
issues.

Follow-up inspection found that many short inline-equipment process spans were
rendered without arrowheads. The renderer now scales arrowheads for these spans.
The original saved-byte audit above is intentionally immutable; a fresh-render
probe of the 11 incomplete instrument/control records is recorded separately in
`../svg_compact_arrow_repair_probe_v1/`. That probe exactly reconstructs 10/11;
one multi-stage case still has ambiguous visible label association.

## Files

- `failure_table.csv` — reviewable per-task status and failure details.
- `records.json` — full expected/recovered relationship records.
- `summary.json` — totals and counts by question family.

The 14-unit label cutoff correction improves coverage from the prior zero-node
result for the default renderer, but unresolved cases remain unsupported for
independent SVG verification. SVG reconstruction and SVG-guided PNG
corroboration are distinct from independent PNG-to-graph reconstruction.

## Reproduction

```bash
uv run python scripts/audit_svg_reconstruction_coverage.py \
  --run docs/evidence/research_v4_common_development_20261203 \
  --out docs/evidence/research_v4_svg_reconstruction_audit_v1
```

# Compact process-arrow rerender probe

The renderer change was applied to the 11 incomplete instrument/control records from the SVG audit. Fresh saved SVG and PNG artifacts independently reconstructed exactly on 10/11 records. The parser received only each serialized SVG; the source graph was used to construct a fresh render and to compare relationships after reconstruction. The remaining incomplete case has ambiguous visible label-to-symbol association. This does not revise the immutable source dataset or the earlier 61/96 saved-SVG audit. It is not a PNG parser result.

Reproduce with `uv run python scripts/build_short_pipe_arrow_probe.py`.

# Heterogeneous instrument tag-reassignment interventions v1

Each family uses the same two-branch process/instrument graph, question wording, process route, measurement links, signal links and layout. The two control-valve tags are reassigned between their symbols; the executable route/instrument oracle recomputes the resulting tag answer. The rendered SVG comparison requires all non-label primitives to be identical, and changed PNG pixels must lie inside the two reassigned valve-label bounds.

All six images passed graph, oracle, geometry, image, visual-quality and raster validation. The process-only SVG reconstruction matched for every state. Instrument associations are not yet reconstructed independently from pixels, so the evidence does not claim full visual verification of the signal chain. The three families are seeded instances of one topology class; human review is pending.

Rebuild with `uv run python scripts/build_heterogeneous_tag_interventions.py`. Existing evidence is never overwritten.

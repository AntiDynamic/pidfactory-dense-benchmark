# PID2Graph seeded redraw prototype

This is the first working bridge from annotated real-drawing topology to a
PIDFactory vector redraw. It uses three PID2Graph GraphML samples as seeds,
contracts connector and arrow chains into object-level links, treats crossing
nodes as barriers, preserves seed connector waypoints, perturbs object
positions slightly with a deterministic seed, redraws supported classes with
original PIDFactory SVG glyphs, and assigns neutral tags from an independent
deterministic random stream.

The output is a **topology-seeded redraw**, not an independent process model.
PID2Graph's graph is undirected and does not provide port roles, instrument
service, or directed flow. Connector contraction follows the paths present in
the annotation graph; crossings are not traversed. Most routes reuse seed
connector waypoints; this version does not globally reroute the full graph. It
does not infer circuit transitions or engineering intent. Its questions are
limited to counts of visible object classes, and the private key is separate
from each model-facing `request.json`.

## Reproduce

```bash
uv run python scripts/generate_pid2graph_seed_gallery.py \
  --seed-graphml docs/evidence/pid2graph_seed_redraw_v1/sources/pid2graph_open100_00_large.graphml \
  --seed-graphml docs/evidence/pid2graph_seed_redraw_v1/sources/pid2graph_open100_01_small.graphml \
  --seed-graphml docs/evidence/pid2graph_seed_redraw_v1/sources/pid2graph_open100_03_medium.graphml \
  --out docs/evidence/pid2graph_seed_redraw_v1/generated \
  --seed 7301
```

The script writes each SVG/PNG, raw annotation graph, collapsed undirected
object graph, answer-free request, separate private answer file, hashes,
provenance, saved-SVG object agreement checks, PNG decode checks, and a contact
sheet. The inputs are included under `sources/` so this replay does not depend
on network access. Those artifact checks do not constitute independent
pixel-to-graph reconstruction.

## Attribution and license

The GraphML seeds are from **PID2Graph**, by Jan Marius Stürmer, Marius Graumann,
and Tobias Koch, hosted on Zenodo:
<https://zenodo.org/records/14803338>. The Zenodo record declares CC BY-SA 4.0.
The selected Open100 source drawings are credited by the dataset to the Energy
Impact Center / <https://www.open-100.com/>. This evidence subdirectory,
including topology-derived redraws, is provided under CC BY-SA 4.0; attribution
and share-alike terms apply to these artifacts. This does not change the
license declared for the rest of the repository.

The redraw glyphs and rendering code are original PIDFactory implementations.
No source pixels are used in the generated images.

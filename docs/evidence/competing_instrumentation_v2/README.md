# Instrumentation evidence v2

The four archived examples each have exactly two parallel process branches. Each branch has one vessel, either two or three control valves, one transmitter, and one controller. The controller is connected to the downstream valve; process-only reasoning leaves multiple valves on the selected route as candidates. A geometry-based nearest-valve baseline selects the upstream decoy. Tags use random unique suffixes.

Graph, question, SVG, PNG, typed SVG reconstruction, and raster corroboration checks are recorded per example. The SVG parser reconstructs process and colored/dashed typed links from visible geometry and symbol roles, without graph IDs or edge metadata. PNG raster checks still corroborate the serialized SVG; independent PNG typed-edge recovery is not implemented. These are two topology classes (two-valve and three-valve branches), with four seeded instances. The examples do not test whether signal position rather than process order determines the answer; the next matched family addresses that shortcut. Model and independent human evaluation remain pending.

The source commit recorded in `manifest.json` is the reproducible generator snapshot for this archived evidence. The script refuses to overwrite existing evidence.

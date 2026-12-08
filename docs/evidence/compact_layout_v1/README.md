# Compact layout v1: selected image evidence

This preview shows two matched legacy and `compact_v1` render pairs from the
offline run `runs/compact-gallery-v2` (seed base 620). Each pair uses the same
typed graph, labels, font, and raster width; the image heights follow each
layout's own aspect ratio. All four originals passed the repository's six
artifact-validation layers: geometry, graph, image, oracle, raster, and visual
quality.

![Two matched baseline and compact P&ID examples](paired_preview.png)

| Pair | Components | Accepted seed | Logical canvas area reduction |
| --- | ---: | ---: | ---: |
| Separation/recovery | 50 | 10627 | 47.5% |
| Pump distribution | 100 | 21643 | 33.5% |

The full gallery is generated locally and ignored by Git because its private
subdirectory contains executable validation questions and answers. No model
inference ran for this evidence. The improvement is reduced canvas area; the
layout still has long straight equipment runs and substantial open space. It
does not yet match the irregular process density of the supplied reference.

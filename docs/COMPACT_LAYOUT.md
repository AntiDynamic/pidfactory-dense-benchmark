# Compact industrial layout (first image-generation increment)

`compact_v1` is an opt-in floorplan for the existing typed industrial-region
generator. It computes each physical column width from the modules assigned to
that column and sets row centers from branch and instrument extents. The
equipment spacing and graph semantics stay the same. The default remains
`legacy`, so existing generation runs are unchanged.

## Generate an offline comparison gallery

From the repository root, run:

```sh
uv run python scripts/generate_compact_layout_gallery.py \
  --output runs/compact-review --seed 620 --samples 3 --max-attempts 4
```

The script makes matched legacy and compact drawings for two existing process
architectures and three component-count bands. Each pair uses the same
structural seed. Rendering and the repository's existing six artifact checks
run locally; no model API is called. PNG width grows with the diagram's
logical width, while image height follows each layout's own aspect ratio, so
the pair does not have an equal-pixel budget. Output directories are
create-only: an existing path is never overwritten. Retries are finite, and
the manifest records rejected candidates and any cells that could not be
filled. Inspect `index.html` for side-by-side images and open each full-size
PNG when reviewing text and symbols.

Each accepted diagram includes its PNG, SVG, typed graph, and validation
report. The `private/` subdirectory contains the executable question and
answer used only as a validation witness; keep it out of published benchmark
inputs. The manifest records seeds, hashes, canvas-area reduction, validation
layers, retries, and whether any model inference ran.

## Current gallery evidence

The first fixed-width pass showed that the 100-component images could not
reliably pass the existing saved-image checks at 3200 pixels wide. The
adaptive-width pass addresses that rendering limit without changing or
weakening those checks. In the recorded run, all 18 requested matched pairs
were accepted across the 25, 50, and 100 component bands, with no deficit
cells. Five candidates were rejected by existing visual-quality checks before
the affected cells were filled by later bounded attempts. Mean logical canvas
area reduction was 39.5% across accepted pairs (43.6% at 25 components, 40.8%
at 50, and 34.1% at 100). This measures canvas area, not drawing density or
model difficulty.

[Selected matched image previews](evidence/compact_layout_v1/README.md) show a
50-component separation/recovery pair and a 100-component pump-distribution
pair. The full local gallery includes all 18 pairs and the manifest.

The first compact layout reduces unused canvas area while preserving the
canonical typed graph and the executable answer. It still arranges equipment
in regular module rows and does not yet produce the dense, irregular process
circuits seen in the supplied industrial reference. The gallery reuses the
existing question construction as a correctness witness; it does not improve
question variation or establish that a vision model finds these images hard.
Those are follow-up tasks after visual review of this image-generation pass.

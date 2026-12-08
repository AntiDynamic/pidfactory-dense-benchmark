# Validation and evidence integrity

[Documentation](docs/README.md)

A task must be semantically correct, visually consistent with its graph, answerable under the stated question and internally traceable. PIDFactory uses separate checks on these boundaries; acceptance is not based on a model agreeing with the reference answer.

## Validation layers

| Layer | What is checked |
| --- | --- |
| Graph | Stable identities, endpoint resolution, port roles/media, occupancy, typed links and supported graph structure |
| Geometry and visual artifacts | Component/label bounds, unintended contacts, routing, declared crossings, visual markers, SVG and raster properties |
| Oracle | Known executable program, valid arguments and independent recomputation of the declared answer |
| Task and provenance | Schema, answer representation, image references, declared evidence, hashes and pair contracts |

See [validate.py](src/pidfactory/validate.py), [pipeline.py](src/pidfactory/pipeline.py) and the [rulebook](RULEBOOK.md) for implementation and scoped rule definitions.

## Persisted artifact verification

```sh
uv run pidfactory validate --run runs/sample
```

[runverifier.py](src/pidfactory/runverifier.py) reads the actual saved manifest, graphs, SVGs, PNGs, task records and paired artifacts. It checks paths, hashes, saved vector geometry, decoded raster properties, provenance and recomputed answers before using regeneration as a secondary cross-check. It reports failures rather than substituting regenerated files.

A consistent manifest is not a cryptographic signature. An adversary able to replace all artifacts and hashes can create a new self-consistent package.

## Visual evidence

The [SVG reconstruction module](src/pidfactory/visual_reconstruction.py) recovers relationships from supported visible drawing primitives without relying on hidden graph metadata. Unsupported or ambiguous geometry is reported instead of guessed. SVG reconstruction and raster-support checks are not equivalent to independent full PNG interpretation.

The [answerability module](src/pidfactory/answerability.py) evaluates all feasible completions within an explicitly bounded intervention family. A unique answer across completions establishes determinacy in that family; conflicting answers establish underdetermination. The conclusion does not extend to arbitrary unmodeled completions.

## Review and shortcuts

```sh
uv run pidfactory screen-shortcuts --run runs/sample
uv run pidfactory review-pack --run runs/sample
```

Shortcut screens test selected leakage and trivial baselines; they do not prove that no shortcut exists. The review pack includes answers and diagnostic overlays. Use the separate `blind-review-export` command for independent review and keep its owner mapping private.

Automated acceptance is evidence for the implemented checks, not a substitute for reviewer judgment about readability, fairness or standards compliance. Freeze the dataset, review the actual delivered images, record ambiguous cases and report agreement independently.

## Verification practice

Use positive, negative and metamorphic tests. Mutations should include missing or changed labels, invalid graph endpoints, unintended contacts, corrupted saved artifacts and altered reference answers. Pair tests should check the declared answer relation, not only image similarity.

See the [test strategy](docs/TESTING_STRATEGY.md), [engineering reference](docs/ENGINEERING_REFERENCE.md) and [research evidence](docs/RESULTS.md).

# System architecture

[Documentation](docs/README.md)

PIDFactory treats the diagram as a view of a typed semantic graph. The graph contains the identities and connections needed to answer questions; the renderer determines their visual presentation. Evaluation is a separate consumer of the verified artifact.

## Pipeline

```mermaid
flowchart TD
    Config[GeneratorConfig] --> Grammar[Graph grammar and rewrites]
    Grammar --> Graph[DiagramGraph]
    Graph --> Layout[GeometryIR and routing]
    Graph --> Oracle[Question program]
    Layout --> Draw[SVG and PNG]
    Draw --> Validate[Artifact validation]
    Oracle --> Validate
    Validate -->|Accept| Package[BenchmarkTask and manifest]
    Validate -->|Reject| Failure[Rejection record]
    Package --> Verify[Saved-run verifier]
    Verify --> Export[ModelFacingRequest]
    Export --> Infer[Isolated inference gateway]
    Infer --> Cloud[OpenAI / Gemini APIs]
    Infer --> Local[llama.cpp / mock]
    Cloud --> Score[Scorer and report]
    Local --> Score
    Package --> Score
```

## Domain model

The [semantic schema](src/pidfactory/domain/schema.py) defines equipment, ports, junctions and connections. A port declares its role, medium, side, offset and optional circuit. Edges distinguish process pipes, utility pipes, measurement links and control signals. The port-aware graph uses explicit internal transitions for traversal; a heat exchanger's separate circuits do not become connected merely because they share a symbol.

Junctions are explicit semantic objects. Visual crossings are geometric events and do not imply graph edges. Direction describes the depicted design, not actual physical flow.

## Implementation

| Layer | Source | Responsibility |
| --- | --- | --- |
| Configuration | [config.py](src/pidfactory/config.py) | Validated profiles, seed, quotas and rendering settings |
| Graph synthesis | [domain/](src/pidfactory/domain/) | Motifs, typed rewrites, regions, internal circuits and interventions |
| Geometry | [layout/](src/pidfactory/layout/) | Placement, orthogonal routing, ports, framing and crossing quality |
| Rendering | [render.py](src/pidfactory/render.py) | Original SVG symbols, labels, line styles and PNG rasterization |
| Question logic | [oracle.py](src/pidfactory/oracle.py), [oracle_registry.py](src/pidfactory/oracle_registry.py) | Question selection, typed programs and independent answer computation |
| Generation | [pipeline.py](src/pidfactory/pipeline.py), [tasks.py](src/pidfactory/tasks.py) | Bounded generation, quality checks, persistence and manifests |
| Validation | [validate.py](src/pidfactory/validate.py), [runverifier.py](src/pidfactory/runverifier.py) | Independent checks on graph, geometry, task and saved bytes |
| Controlled variants | [pairs.py](src/pidfactory/pairs.py), [answerability.py](src/pidfactory/answerability.py) | Paired layout/topology variants and finite evidence-sufficiency analysis |
| Inference boundary | [model_io.py](src/pidfactory/model_io.py), [local_vlm.py](src/pidfactory/local_vlm.py) | Answer-free requests and local model execution; see [cloud provider guide](docs/CLOUD_VLM_SMOKE.md) for OpenAI and Gemini |
| Evaluation | [evaluate.py](src/pidfactory/evaluate.py), [report.py](src/pidfactory/report.py) | Response states, pair scoring and reports |

## Cloud inference and operational controls

The documented cloud workflow supports OpenAI Responses and Gemini Developer API image-question requests, explicit network opt-in, isolated contexts, incremental response persistence, resume with unchanged inputs, and local HTML reports. OpenAI paid calls require explicit spend authorization; optional budget guards and provider-specific billing constraints are described in the [cloud guide](docs/CLOUD_VLM_SMOKE.md). Provider errors are recorded separately from reasoning failures. Credentials remain outside benchmark artifacts.

## Artifact and trust boundaries

The owner-side run stores graphs, answers, oracle arguments, validation and provenance. These files are not model inputs. The image-question condition supplies the permitted PNG, question, response schema and settings. Diagnostic conditions may substitute question-only or neutral graph evidence; scores from those conditions remain separate.

The saved-run verifier reads persisted artifacts before any secondary regeneration check. A valid regenerated image cannot substitute for an invalid saved image. Hashes establish artifact identity and internal consistency, not proof of authorship against an adversary who can replace the complete package.

## Reproducibility

Configuration, canonical graph content, deterministic seed streams and versioned question programs define a replayable experiment. The same code, settings and graphics environment are required for exact raster replay. Separate semantic graph identities from typed-isomorphism classes and raster hashes: different tags, positions or pixels need not represent a different process structure.

For configuration and output contracts see [generation](docs/GENERATION.md) and [tasks and data](TASKS_AND_DATA.md). For correctness and inference boundaries see [validation](VALIDATION.md) and [evaluation](EVALUATION.md).

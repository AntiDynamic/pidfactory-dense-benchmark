# PIDFactory — Visual Intelligence Evaluation Platform

PIDFactory is a programmable Visual Task Factory for building reproducible, graph-grounded evaluations of multimodal AI. Industrial piping and instrumentation diagrams (P&IDs) provide a demanding testbed for perception, connectivity, compositional reasoning and evidence sensitivity.

## Platform capabilities

| Layer | Purpose |
| --- | --- |
| Task synthesis | Seeded graph generation, typed equipment and connections, configurable complexity and solution witnesses |
| Visual generation | Port-aware layouts, orthogonal routing and SVG/PNG industrial diagrams |
| Ground truth | Executable graph oracles, semantic checks and rendered-artifact validation |
| Controlled interventions | Direction changes, connectivity edits, bypass changes, signal rewiring, equivalent layouts and evidence masking |
| Evaluation | Exact and semantic scoring, matched-pair consistency and capability-level comparisons |
| Research studio | Benchmark exploration, diagnostic analysis and reproducible evidence packages |

## Technology stack

- **Core:** Python, graph algorithms, typed graph grammars, structural graph equivalence and deterministic generation.
- **Visual artifacts:** SVG and PNG, programmatic industrial diagram rendering and geometry-aware verification.
- **AI inference:** OpenAI API and Google Gemini API (documented cloud evaluation adapters); local evaluation with llama.cpp and model families including Qwen3-VL, InternVL, SmolVLM and Gemma.
- **Data and reproducibility:** JSON/JSONL, CSV, seeded generation, private reference answers and benchmark manifests.
- **Engineering:** Git, GitHub, automated tests, command-line workflows and a web-based research interface.

The documented cloud adapters use OpenAI Responses (`gpt-5.5`) and Gemini Developer API (`gemini-3.1-pro-preview`), with explicit network and spend opt-ins and incremental result persistence. See the [cloud evaluation guide](CLOUD_VLM_SMOKE.md) for configuration and billing constraints. Never commit API credentials.

## Evaluation philosophy

A meaningful benchmark tests not only whether an answer is correct but whether the model responds appropriately when the evidence changes.

| Intervention | Expected behavior |
| --- | --- |
| Meaning-changing edit | Update the answer when decisive evidence changes |
| Meaning-preserving redraw | Preserve the answer across equivalent layouts |
| Evidence removal | Recognize when the answer cannot be determined |

Expected answers are question-dependent. Controlled variants should be verified against their underlying graph and rendered evidence before inclusion.

## Production direction

The platform aims to support scalable generation, provider-independent inference, bounded concurrency, resumable evaluation, model-version tracking, regression suites and informative test selection. These are design objectives, not blanket claims of completed production readiness.

## Further documentation

- [Generation](GENERATION.md)
- [Validation](../VALIDATION.md)
- [Evaluation](../EVALUATION.md)
- [Architecture](../ARCHITECTURE.md)
- [Tasks and data](../TASKS_AND_DATA.md)
- [Research studio](RESEARCH_STUDIO.md)
- [Experimental results](RESULTS.md)

Consult the experiment-specific evidence for measured results and limitations. Synthetic diagrams are evaluation artifacts, not engineering-approved plant drawings.

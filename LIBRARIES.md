# Python stack, official documentation and dependency strategy

[Documentation home](docs/README.md) · [Product vision](docs/VISION.md)

> This document defines design and acceptance contracts, including proposed capabilities. For demonstrated behavior, use the current source and [research evidence](docs/RESULTS.md); do not interpret every specification as implemented.

**Target runtime:** Python **3.13** (mature, mainstream ecosystem) on Windows PowerShell as the primary developer setup. Python 3.14 is the current feature release at research time but should not be the minimum if dependencies/Windows builds are less convenient. Official versions: https://www.python.org/doc/versions/ . Include a Python >=3.13,<3.15 project constraint if 3.14 works in CI, or restrict to 3.13 if incompatibility is observed.

## Required / preferred dependencies

| Purpose | Primary choice | Official docs | Why / caveats |
|---|---|---|---|
| Dependency management | `uv` + `pyproject.toml` | https://docs.astral.sh/uv/guides/projects/ | reproducible lock, `uv sync`, `uv run`; add pip venv alternative |
| CLI | `Typer` | https://typer.tiangolo.com/ | typed subcommands and CLI help |
| CLI display | `Rich` (optional) | https://rich.readthedocs.io/ | tables/progress; plain terminal fallback |
| Boundary validation | `Pydantic` v2 | https://docs.pydantic.dev/latest/ | schemas, validators, typed JSON exports |
| Graph engine | `NetworkX` | https://networkx.org/documentation/stable/reference/ | paths, reachability, components, typed multigraph adapters, graph isomorphism |
| Vector graphics | `svgwrite` or stdlib XML | https://svgwrite.readthedocs.io/en/stable/ | explicit deterministic drawing, owned primitives |
| Rasterization | `CairoSVG` | https://cairosvg.org/documentation/ | SVG to PNG, test Windows Cairo dependencies; keep converter swappable |
| Image QA | `Pillow` | https://pillow.readthedocs.io/ | size, sanity checks, crop/audit images; NOT independent proof of topology |
| Test runner | `pytest` | https://docs.pytest.org/en/stable/ | unit/integration/negative fixtures |
| Property testing | `Hypothesis` | https://hypothesis.readthedocs.io/ | randomly generated valid/invalid structures and shrinkable failures |
| Lint/format | `Ruff` | https://docs.astral.sh/ruff/ | fast consistent checks |
| Static type checks | `mypy` or `pyright` (optional) | https://mypy.readthedocs.io/ | confidence at boundary and graph types |

Do not pin exact versions from memory. Query PyPI/current release notes, choose tested compatible ranges, create a lock file, and document tested versions in the actual README. NetworkX 3.7, CairoSVG 2.9.1 and svgwrite 1.4.3 appeared in research results as of Nov 2026; **verify before pinning**. Minimize imports and startup latency.

## Carefully selected optional libraries

| Use | Option | When to add |
|---|---|---|
| Layout | Eclipse ELK via supported bridge/service | Only if deterministic local layout with port constraints can't cover chosen patterns; https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html |
| Geometry | `shapely` | Segment intersection/overlap/clearance checks if pure Python geometry becomes unreliable; https://shapely.readthedocs.io/ |
| Constraint solving | Google OR-Tools | For advanced routing/placement only if needed; https://developers.google.com/optimization |
| Data analysis | `pandas`, `numpy` | Useful for report stratification and statistical calculation; standard library can suffice for first pass |
| Structured report | `Jinja2` | Static local HTML templates; do not add web server requirement |
| Schema documentation | `jsonschema` | Only if external consumer schema validation demands it |
| Provider adapters | official OpenAI, Google GenAI, Anthropic SDKs | OPTIONAL extras after offline factory succeeds; verify image input formats, current model IDs, quotas/prices and SDK licensing |

## Rejected as default architecture choices

- **pyDEXPI** as a direct dependency: its upstream code is AGPL-3.0. It provides useful research/reference documentation; do not silently create copyleft obligations for a potentially reusable commercial project. https://github.com/process-intelligence-research/pyDEXPI
- **Diffusion or generative-image APIs per drawing:** nondeterministic symbols/connectivity and per-image cost; could be an optional stress-test visual transformation only after oracle integrity is preserved.
- **LLM to decide correctness of its own tasks:** creates circular evaluation and inconsistent answers. Use executable oracles and independent checks.
- **OCR as proof of image correctness:** OCR may help local diagnostics but cannot certify graph connectivity and can introduce its own errors.
- **Full CAD / GUI editor:** outside the core evaluation scope; prioritize the CLI and static report.
- **Graphviz-only orthogonal edge routing without port geometry tests:** its documented `splines=ortho` limitations can break required semantics: https://graphviz.org/docs/attrs/splines/

## Windows setup constraints

- Provide PowerShell instructions using `py -3.13 -m venv .venv` or `uv python install 3.13`; commands must work on Windows without bash continuation characters.
- CairoSVG's native Cairo dependency can be problematic on some Windows systems. Test early; if unavailable, implement a pluggable fallback renderer (e.g. a locally available converter) and document deterministic output tradeoffs. Don't declare offline demo complete unless PNG was actually produced.
- Avoid ImageMagick external binary requirement when possible. No hard-coded POSIX paths.
- Keep all API adapters behind opt-in extras. Offline tests should not import provider SDKs on module import.

## License diligence

For EVERY dependency and downloaded asset record: package, exact version, license, official source, obligations and use. DEXPI's specification is CC BY 4.0 and requires attribution when reused: https://dexpi.org/specification/2.0.1/html/index.html . ISO/ISA/PIP standards full figures/tables can be restricted. Original simplified icon geometries should be labeled a **project-defined educational symbol set**, not certified ISO/ISA.

## Configuration parser note

The included example config uses `.yaml`; implement parsing with a reviewed `PyYAML` release (https://pyyaml.org/wiki/PyYAMLDocumentation), using `yaml.safe_load` only, schema-validate using Pydantic, and never use arbitrary YAML object construction. To avoid this dependency entirely, the agent may change the config format to TOML and update all documented examples consistently.

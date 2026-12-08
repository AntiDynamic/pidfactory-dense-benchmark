# Library notices and standards scope

## Locked runtime dependencies

Versions below were installed from `uv.lock` on 2026-11-23 with Python 3.13.17. The lockfile is authoritative; this table is a human-readable notice.

| Package | Version | License metadata observed locally | Use |
|---|---:|---|---|
| cairosvg | 2.9.1 | LGPL-3.0-or-later | SVG → PNG rasterization |
| networkx | 3.7 | See upstream distribution metadata | Graph projections and reachability cross-checks |
| pillow | 13.0.0 | See upstream distribution metadata | PNG decode, size and nonblank QA |
| pydantic | 2.14.4 | See upstream distribution metadata | Typed boundary schemas and config validation |
| pyyaml | 6.0.4 | MIT | Safe config parsing |
| rich | 14.3.4 | MIT | CLI diagnostics |
| svgwrite | 1.4.3 | MIT | Deterministic SVG generation |
| typer | 0.29.2 | See upstream distribution metadata | CLI |

Development tools in the lockfile: hypothesis 6.170.17, mypy 1.20.2, pytest 9.2.0, pytest-cov 7.1.0, ruff 0.17.6, and their transitive dependencies.

## pyDEXPI

The owner explicitly permitted pyDEXPI use: “i mean its ok dont think of license and all you can use pyDEXPI if needed its allowed” (`docs/DECISIONS.md`, ADR-001). It is **not** a runtime dependency in this build. The project-owned typed graph already provides deterministic ports, junctions, process/signal separation and executable oracles; adding pyDEXPI would not improve those P0/P1 gates. If future DEXPI interchange requires it, record the exact version and obligations here and in `uv.lock` before adoption.

The local, ignored `pyDEXPI_docs/` checkout identifies itself as pyDEXPI 2.1.0 under AGPL-3.0. The current official pyDEXPI documentation says the package reads/writes DEXPI 2.0.1 XML/JSON and provides graph queries, validation, rendering, serialization and synthetic-P&ID utilities. These are meaningful future interop capabilities, but none is currently required by PIDFactory's in-memory oracle pipeline; no dependency was added. A future adapter should be evaluated as a separate integration with explicit license notice/compatibility review, rather than linked into the current runtime without measuring the benefit.

## Engineering source-use notes (2026-11-29)

- DEXPI Specification 2.0.1 is published under CC BY 4.0 according to its official page; cite and attribute if we adapt material. No standard symbols were copied into the renderer.
- ISA's public ISA5.1 page lists ANSI/ISA-5.1-2024 and states that ISA IP must not be entered into AI tools or used to create AI-derived works without permission. This audit used only public scope/version metadata; no ISA standard text or table was processed into code.
- SA Water TS112 is reachable online, but its own front matter restricts reproduction and says its use is for the intended recipient. Do not redistribute the PDF or figures; obtain permission/current controlled copies before any detailed adoption.
- Water Corporation DS81 is a copyrighted owner-specific public reference, currently identified as Ver 1 Rev 7. This repository links it and records only high-level scope/section references; it does not redistribute tables or symbol drawings.

## Standards scope

The symbols, line styles and legend in `src/pidfactory/domain/symbol_legend.py` are original, simplified conventions for this benchmark. They are not copied ISO/ISA/DEXPI figures and do not establish compliance with any published standard. Any statement about real-plant safety, engineering adequacy or certification is explicitly out of scope.

The local `pyDEXPI_docs/` checkout is reference material only, ignored by Git, and is not imported, copied into outputs, or distributed.

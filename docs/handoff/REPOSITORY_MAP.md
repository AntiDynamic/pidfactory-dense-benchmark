# Repository and implementation map

The source tree is the authoritative implementation. Use this map to locate the relevant modules and artifact contracts.

## Data flow and invariants

Config + seed → typed semantic graph → bounded rewrites → candidate layout/geometry → SVG and PNG → graph/oracle/geometry/raster/task validation → saved run → independent saved-byte verification → frozen evaluation inputs → isolated provider → raw responses → exact scoring and paired evaluation → report.

Semantic graph is coordinate-independent. Process pipes, measurement associations and control signals have distinct edge kinds; graph reachability must use process pipes only. Ports have direction/media, explicit junctions are not visual crossings, and drawn design direction is not proof of actual flow/valve state. A graph-valid sample is not a visual task until rendered, independently validated and answerable. Canonical hashes exclude run paths and timestamps, not meaningful semantic changes. Tags/layout changes do not establish topology novelty. Keep model-facing PNGs free of hidden answer or generator clues; audit overlays and graphs are owner-only.

## Production Python package (src/pidfactory)

| File | Responsibility |
| --- | --- |
| `__init__.py`, `__main__.py`, `cli.py` | Package and CLI entry points; argument validation, command routing and structured errors. |
| `config.py`, `canonical.py`, `errors.py` | Typed config, stable canonicalization/hashes, named failure contract. |
| `domain/schema.py` | Pydantic semantic component/port/junction/connection/graph types and enums. |
| `domain/graph.py` | Typed graph projections, connectivity, bounded path enumeration, semantic hash. |
| `domain/patterns.py` | Base motifs, scope assumptions, explicit legacy/expanded production sets. |
| `domain/grammar.py`, `domain/rewrites.py`, `domain/seeding.py` | Deterministic composition, bounded typed transformations, provenance, separate seeded streams. |
| `domain/family_quota.py`, `domain/complexity.py` | Family balancing and bounded structural/geometry proxies (not measured model difficulty). |
| `domain/symbol_legend.py` | Original synthetic component and edge conventions. |
| `layout/geometry.py`, `layout/planner.py`, `layout/routing.py`, `layout/framing.py` | Geometry IR, topology-aware placement, orthogonal routing, deterministic alternatives and framing. |
| `layout/quality.py`, `raster_audit.py`, `render.py` | Geometry/SVG quality classification, final-pixel checks and SVG/PNG rendering. |
| `oracle.py`, `oracle_registry.py` | Question selection, scalar answer normalization, independent executable truth and evidence checks. Never use a model to manufacture keys. |
| `validate.py`, `runverifier.py` | Graph/geometry/image/oracle/task validation and independent persisted-byte/provenance checks. Fail closed on corruption. |
| `pipeline.py`, `tasks.py`, `task_schema.py` | Compose validated candidates, manage bounded attempts, run manifests and task records. |
| `pairs.py`, `diversity.py`, `shortcuts.py` | Invariant/counterfactual variants; exact typed isomorphism (WL prefilter is not proof); answer/ID/semantic shortcut screening. |
| `reviewpack.py`, `blind_review.py` | Answer-bearing audit package vs separately isolated reviewer package. Do not distribute owner mapping. |
| `model_io.py` | Minimal model-facing request, input conditions, schema and image/graph integrity. |
| `local_vlm.py` | Local llama.cpp subprocess, loopback transport, input construction, response parsing, backend guard, rotation and runtime metadata. |
| `evaluate.py`, `report.py` | Freeze, incremental persistence, resume/retry, typed scoring, pairs and labeled HTML/JSON/CSV reporting. Mock and real local are distinct; live cloud adapter is unavailable. |

## Root documents

- `README.md`: public-facing project overview, install, CLI, evaluation and status.
- `AGENTS.md`: canonical coding-agent policy; `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md` and `rules/rules/engineering.mdc` are agent-specific pointers. The former secondary policy is retained in the [historical archive](../archive/README.md), not as a competing policy.
- `CONTRIBUTING.md`: human/agent branch, review, testing, platform and evidence rules.
- `ARCHITECTURE.md`, `TASKS_AND_DATA.md`, `RULEBOOK.md`, `VALIDATION.md`, `EVALUATION.md`, `CLI_AND_ACCEPTANCE.md`: technical specifications and acceptance requirements.
- `RESEARCH.md`, `LIBRARIES.md`, `ROADMAP.md`: research basis, dependency choices, product direction. Current status is in [WORK_PLAN](WORK_PLAN.md).
- [Historical review records](../evidence/visual_repair_bundle/source_review/) and [archived review bundle](../archive/README.md): historical review material; do not give to a blind reviewer.
- `pyproject.toml`: package, Python >=3.13,<3.14, runtime/development requirements, Ruff, strict mypy, pytest markers. `uv.lock`: reproducible resolved dependencies. `.python-version`, `.editorconfig`, `.gitignore`, `.env.example`: environment and hygiene. Metadata declares proprietary license.

## GitHub governance and automation

| Path | Use |
| --- | --- |
| `.github/workflows/ci.yml` | Ubuntu routine PR/main checks: locked sync, Ruff, mypy, fast pytest, one offline CLI integration, build. No real inference. |
| `.github/workflows/release-verification.yml` | Manual full-suite release workflow with 120-minute timeout, doctor/self-test, offline demo, validation, build. Verify it is dispatchable at target ref; workflow_dispatch may require default-branch presence. |
| `.github/PULL_REQUEST_TEMPLATE.md` | Scope, actual verification, risk, evidence, review. |
| `.github/ISSUE_TEMPLATE/01-feature.yml`, `02-bug.yml`, `03-maintenance.yml`, `config.yml` | Feature, bug, maintenance and issue intake. |
| `.github/dependabot.yml` | Dependency update automation; review lock changes and compatibility. |
| `.github/CODEOWNERS.example` | Example, not active protection or proof of required reviewers. |

A feature branch push does not itself guarantee CI execution. Do not claim branch protection, approvals, workflow runs or release status unless observed.

## Scripts, examples and tests

- `examples/config.yaml` legacy sample; `examples/expanded_v2.yaml` and `expanded_v2_branches.yaml` opt-in grammar examples. Never silently change legacy profile.
- `scripts/audit_saved_quality.py`, `contact_sheet.py` inspect saved images; `grammar_diversity_experiment.py` compares graph-only classes; `multiseed_evidence.py` performs heavier experiments; `render_expanded_examples.py` renders targeted examples (may write evidence, use a scratch worktree/output when reproducing); `run_local_vlm_smoke.ps1` Windows-specific runner with memory guards/telemetry/resume.
- `tests/conftest.py` session fixture cache with independent copies and deep copy; `tests/unit/` pure and focused cross-module contracts; `tests/property/test_determinism_and_metamorphics.py` seeded properties; `tests/integration/test_cli.py` CLI end-to-end; `tests/negative/` mutated corrupt graphs, SVGs, rasters and saved runs; `tests/test_diversity.py` diversity checks. See [test matrix](TEST_RELEASE.md).

## Documentation and evidence directory

Superseded general engineering playbooks and prompts are available in the [historical archive](../archive/README.md). `docs/ADR.template.md`, `PROJECT_BRIEF.template.md`, `TASK_PLAN.template.md` are templates.

Project-specific: [DECISIONS](../DECISIONS.md), [LIBRARY_NOTICES](../LIBRARY_NOTICES.md), [ENGINEERING_REFERENCE](../ENGINEERING_REFERENCE.md), [RULE_TRACEABILITY](../RULE_TRACEABILITY.json), [TESTING_STRATEGY](../TESTING_STRATEGY.md), [VALIDATION_EVIDENCE](../VALIDATION_EVIDENCE.md), [GRAMMAR_EXPANSION](../GRAMMAR_EXPANSION.md), [LOCAL_VLM_EVALUATION](../LOCAL_VLM_EVALUATION.md), [MODEL_COMPARISON_M19_2](../MODEL_COMPARISON_M19_2.md), [VULKAN_STABILITY_M19_2_1](../VULKAN_STABILITY_M19_2_1.md), [VISUAL_REASONING_ANALYSIS](../VISUAL_REASONING_ANALYSIS.md). `docs/evidence/` holds selected historical images, hash records, review bundles and frozen manifests; do not overwrite them.

## Saved run contract (generated, normally ignored)

```text
runs/<unique-id>/
  manifest.json        seed/config/provenance, accepted/rejected, counts, pairs, hashes
  tasks.jsonl          questions, answer types, reference answers and oracle/evidence
  graphs/              persisted semantic graphs
  diagrams/            SVG and PNG
  pairs/ and pairs.jsonl  paired variant files and task records
  validations/         recorded per-task validation results
  validation_report.json independent saved-run validation output
  evaluations/<id>/    preflight, frozen inputs, response JSONL, metrics, pair results
  report/              generated static report and machine-readable summaries
```

Actual filenames can vary by version. Inspect manifest/schema and validate; do not guess missing files or reconstruct keys from thumbnails. Keep new run outputs separate and label condition/version/platform. Owner-only maps, raw responses and audit packages are not model inputs.

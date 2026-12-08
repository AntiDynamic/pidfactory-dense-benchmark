# Repository inventory and architecture

Audit date: 2026-12-01. Target is the clean development checkout at `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5`.

## Git state

- Default branch: `origin/HEAD -> origin/main`, at `ba5f207c55f9fddd48821edb34263f6e06424198` (2026-11-24).
- Checked-out development branch: `feature/m18-compositional-grammar`, tracking its remote, at `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5` (2026-11-30).
- The checked-out HEAD exactly equals the supplied checkpoint. It is 19 commits ahead of `origin/main`; `origin/main` is an ancestor, not a newer branch. The feature branch includes later M18/M19 work. The tree’s historical diff against main is substantial (86 paths, 7,580 insertions and 208 deletions from main to feature), including the model adapters, handoff docs and selected evidence. Do not switch to main for this work.
- No local `main` branch was present. Clone fetched `origin/main`, the development branch and dependabot refs. No tags were listed in the observed recent history.
- Working tree was clean before writing this audit; see [`git_status.txt`](git_status.txt). No source files were changed.

## Requested documentation inventory

Present at this branch: `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `pyproject.toml`, `uv.lock`, every file under `docs/handoff/` (`README.md`, `EVALUATION_RUNBOOK.md`, `EVIDENCE.md`, `PLATFORMS.md`, `REPOSITORY_MAP.md`, `TEST_RELEASE.md`, `WORK_PLAN.md`), `docs/VISUAL_REASONING_ANALYSIS.md`, `docs/MODEL_COMPARISON_M19_2.md`, and `docs/ENGINEERING_REFERENCE.md`. No requested file in this list is missing.

The handoff marks M19.3 as the latest completed implementation milestone: matched image/question-only conditions and optional graph diagnostic were implemented and frozen, but **inference has not run**. M15 independent blind review and M20 final/release acceptance remain pending. Documentation reports earlier targeted checks and M19.1/M19.2 local model runs, but those claims are not re-executed in this audit.

## Architecture observed in source

The project implements this path:

1. `config.py`, `domain/patterns.py`, `domain/grammar.py`, `domain/rewrites.py`, `domain/seeding.py`: deterministic seed/profile-driven typed graph motifs, optional bounded rewrites and provenance.
2. `oracle.py`: chooses an applicable question family against the graph and produces question text, a typed answer, executable oracle program/arguments and visible evidence IDs. Question generation is graph-first/capability-first in the practical sense: a graph is generated first, then applicable families are tried; the family quota only prefers an underfilled family and can fall back.
3. `oracle_registry.py`, `domain/graph.py`: recompute answers using typed graph queries. Reachability is process-pipe only and key route predicates are cross-checked with a second graph algorithm.
4. `layout/` and `pipeline.py`: deterministic placement/routing, geometry and SVG/PNG rendering.
5. `validate.py`, `layout/quality.py`, `raster_audit.py`, `runverifier.py`: graph/oracle/task checks, SVG and raster checks, then saved-byte, file-hash and manifest/provenance verification. Saved-byte verification is primary; rendering regeneration is only a secondary cross-check.
6. `tasks.py`: bounded attempts; records tasks, graphs, images, pairs, validation reports and manifest hashes in a run directory. `runs/` is ignored by Git.
7. `model_io.py`, `local_vlm.py`, `evaluate.py`: construct condition-specific safe model requests, call local llama.cpp or mock adapter, incrementally persist raw responses, score typed answers and pair relations, and report denominators/errors. Cloud providers remain guarded and unavailable.

Major packages/files: `src/pidfactory/domain/` (schema, motifs, grammar and graph ops); `layout/` (geometry, routing, quality); `tasks.py`, `oracle.py`, `oracle_registry.py`, `validate.py`, `runverifier.py`, `render.py`, `pairs.py`, `diversity.py`, `shortcuts.py`, `model_io.py`, `local_vlm.py`, `evaluate.py`, `blind_review.py` and `reviewpack.py`. Tests exist in unit, property, integration and negative suites. They were not run in Phase 1.

## Research design observations

- Answer calculation is explicit and executable; persisted tasks can be re-checked against saved graphs. It is a graph oracle, not OCR or a visual oracle.
- `--balance-families` balances family counts only. Boolean answers are sampled with positive/negative preferences in some generators, with feasibility fallback; there is no guaranteed per-family Boolean class quota. Historical M14 documentation reports 7/8 Boolean answers true.
- Clean model-facing render profile removes obvious metadata, while the shortcut screen catches exact token leakage, identifiers, marker-state wording and trivial majority baselines. It is deterministic screening, not an empirical question-only model test. Historical crossing wording did leak marker semantics; a corrected template is versioned for new tasks, while M14 is immutable.
- Diversity distinguishes tag/ID-bearing hashes from typed-topology isomorphism classes. A Weisfeiler-Lehman signature is used as a prefilter; exact typed multigraph isomorphism decides classes. Layout count is a coordinate-hint proxy, not a perceptual metric.
- Automated “visual” checks use the graph, generated geometry/SVG and pixel/text-route measurements. They do not independently infer whether a human/model can read the image and recover the keyed answer. Human blind review is still needed.
- Layout pairs mirror a graph and record the same answer. Topology counterfactual construction removes a bypass branch and checks that graph reachability flips; that proves graph-level semantics, not that every raster visibly communicates the difference. Pair validation plus independent image review is required.
- Existing docs report actual Qwen3-VL-2B and 4B GGUF/llama.cpp results (small development samples, with abstentions, failed pairs and three first-attempt 4B Vulkan device-loss errors). M19.3 has a frozen selection but no predictions. No result was run on this laptop.

## Environment/project fit

`pyproject.toml` requires Python 3.13 and `uv.lock` is present. The laptop has Python 3.13, uv, Git, Docker and ample disk, but only 7.4 GiB RAM, Intel integrated graphics and no NVIDIA/CUDA setup. CPU generation/validation are feasible after dependency sync; local Qwen inference is resource constrained. Windows PowerShell runner and historical Windows results must remain intact.

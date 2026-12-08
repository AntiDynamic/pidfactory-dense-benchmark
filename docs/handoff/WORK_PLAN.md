# Work plan and evidence status

## Current status — 2026-12-03

The active implementation plan is [FINAL_IMPLEMENTATION_TRACKER.md](FINAL_IMPLEMENTATION_TRACKER.md); this document's M19 plan below is retained as historical handoff material and must not be treated as the current checklist.

Current implementation checkpoint: `57ea65bf92d3499eba57961d4005a34e07501e6a`; GitHub Actions run [47076567600](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/actions/runs/47076567600) passed. The validated development package at [research_v4_common_development_20261203](../evidence/research_v4_common_development_20261203/README.md) contains 96 tasks across nine operation families, 96 graph-hash groups and 45 typed topology classes; it has not been model-evaluated and is not the final benchmark. A 101-item blinded review package is prepared, with independent responses still pending.

Outstanding current gates include broader shortcut audits, answer-changing intervention and certified-answerability coverage, integrated independent visual verification, a final frozen benchmark, new-set model evaluation, human responses, and a usable research studio. Compute access is unavailable in the last recorded check; this does not block local integration, documentation or demo work. See the tracker for detailed evidence and exact limitations.

## Historical M19 handoff — superseded

The following plan was written against baseline `f66edd6` (2026-11-30). It is preserved for historical reproducibility, not as current task status. Its old pending items and claims should be interpreted using the dated evidence below and the current tracker.

## What has been done

| Milestone | Status and evidence |
| --- | --- |
| M0–M9 | Core typed graph generation, renderer, executable oracles, bounded rewrites, validation, diversity, pairs, offline mock evaluation and reports implemented. Historical seed and acceptance evidence in [VALIDATION_EVIDENCE](../VALIDATION_EVIDENCE.md). |
| M10–M14 | Visual repairs: terminal attachment, label/route geometry, pair framing, exact Q/A and evidence overlays; saved M14 run has 18 main tasks + 7 variants. See [visual repair bundle](../evidence/visual_repair_bundle/). Historical evidence is immutable. |
| M15 | Neutral blind exporter implemented and pixel/hash checks completed. Independent answer-first human/agent review and domain review remain pending. |
| M16 | Cached generated-run fixtures, separate fast/integration/slow tiers and manual release workflow. Historical owner-reported 157/157 in 4,532s has no revision-bound raw output; not final acceptance. |
| M17 | 20-rule register (13 implemented, 7 candidates); directed port and measurement constraints. Original synthetic symbols only, no ISO/ISA/DEXPI certification. Commit 376419f. |
| M18 | `legacy_v1` remains six motifs/five operators; opt-in `expanded_v2` adds two motifs, one stage rewrite and path/branch operations. 32 graph-valid samples per profile, 18 versus 22 typed classes, 5 overlapping. Three rendered examples; not a validated 64-image dataset. Commit e989d23. |
| M19.1 | Real Qwen3-VL-2B local Vulkan smoke: 1 correct, 1 wrong, 1 abstention; scored 1/2; correct/selected 1/3. 29/29 model layers offloaded. Commit 1c095f4. |
| M19.2 | Same nine main questions: 2B 1 correct/2 wrong/6 abstain; 4B 5 correct/1 wrong/3 abstain after error-only retries. Three initial device-loss errors retained; 4B reached 0.43 GiB available RAM. Both had unscorable/failed pairs. Commit 8dc1fe8. |
| M19.2.1 | Targeted OBS-hook-off and batch controls. Two main questions correct under each condition; balanced condition completed four requests, two pair members abstained. No new device loss in small runs; cause of previous failures unknown. 37/37 layers and Vulkan MTMD evidenced. Commit 6b48d2a. |
| M19.3 | Matched image/question-only and optional graph diagnostic implemented; six mains + one layout variant frozen. Two historical crossing wording leaks identified, neutral wording versioned for new tasks. 38 focused tests in 2.79s reported; RAM 3.41 GiB below 6 GiB guard, **no inference or accuracy measured**. Commit f66edd6. |

## P0 next — restore artifacts and execute frozen M19.3

- Verify the exact original run archive and frozen source manifest/image hashes; see [evaluation runbook](EVALUATION_RUNBOOK.md).
- If absent, request the original owner artifacts; a newer regenerated run is a different experiment. Do not edit the old freeze.
- Once authorized and memory guard met, run both matched conditions (six main + one variant each) with the same 4B model/configuration and equivalent prompts. Keep output paths distinct. Save partial outcomes on interruption; retry only request errors with attempt history.
- Report every task, both predictions, state, coverage, latency, pair result, and limitations. Do not infer a capability ranking or causality from six items. Graph-only diagnostic is optional and separate. If GPU unavailable, document the blocker or propose a separately frozen CPU/other hardware condition; don't silently mix results.

Acceptance: exact input identities verified; both condition reports complete or explicitly partial; no image/graph leakage; raw predictions and failures preserved; memory evidence available; no paid calls. No code change required if existing CLI suffices.

## P0 independent review — M15

Prepare blind export from a valid saved run with neutral PNGs and questions only. Keep mapping and reference answers with owner/scorer. Give reviewer no source repo, answer-bearing report, pair relationship, generator metadata or earlier answer-bearing conversation. Ask for independent answers, abstain/illegible/ambiguous reason and visible supporting evidence. Freeze responses before joining mapping/key. Review native-resolution PNGs, not just thumbnails. Distinguish human, independent image-capable AI, domain expert, and automated checks; only actual qualified reviewers can sign their respective gates. Report counts, discrepancies and adjudication. If historical M14 crossing questions leak semantics, record them rather than modifying frozen inputs; review corrected new dataset separately.

## P1 M19.4 — failure analysis and dataset improvement

Analyze actual M19.1–M19.3 errors: tag localization, adjacent versus upstream confusion, crossing vs junction, directed path, control-signal vs process edge, count, layout invariance, counterfactual sensitivity, abstention, formatting and runtime errors. Attribute causes as hypotheses unless directly evidenced. Report confusion by question family, answer class, structural/visual complexity, coverage, and strict pairs. In M14 7 of 8 Boolean mains are true; two crossing questions expose connectedness. Plan a versioned new balanced dataset with both Boolean outcomes where feasible, counterexample templates, explicit marker identity, diverse structural classes and no answer leaks. Add small graph-only oracles/negative fixtures before rendering. Preserve legacy seed/profile and old artifacts. Use graph-only comparison, then 3–6 representative native PNGs before any larger run. Freeze development, validation and holdout splits *before* model evaluation; measure typed isomorphism overlap, not just ID-bearing hash differences. If disjointness is impossible, disclose overlap. Never tune on holdout responses. Larger question counts require owner approval, observed generation yield, and compute budget.

## P1 M20 — release acceptance and scientific report

Follow [TEST_RELEASE](TEST_RELEASE.md). On a clean checkout run full release tests once at candidate SHA, separate cross-platform smoke and deterministic replay, validate saved bytes, audit image answerability, run human/domain review, check rule traceability, license/security and reproducibility. Archive exact manifests, evaluation settings, logs and results with hashes. Run fixed, balanced model comparisons only after a validated freeze; no false leaderboard or certification claims. Publish HTML/JSON/CSV report, sample artifacts, reproducible commands, limitations, and an honest demo. Owner must approve license and publication. Use the product roadmap for direction and the current maintainer-approved release criteria for delivery.

## P2 optional future work — not release blockers unless owner selects

- Fedora/Arch/Linux/macOS independent runner and telemetry; platform portability is valuable, but don't sacrifice valid core generation.
- OpenVINO/Optimum Intel (probe only so far), SYCL, CUDA/ROCm/Metal support where independently demonstrated. CPU comparison is pending. More model families or quantizations are research options, not required downloads.
- Increase grammar/engineering fidelity with source-backed constraints and scoped original symbols. DEXPI import/export, dual-circuit exchangers and advanced instrumentation require separate design/validation decisions. pyDEXPI remains a reference, not runtime dependency; review AGPL obligations first.
- Real cloud providers remain guarded placeholders; owner authorization, official APIs, current pricing, per-call budget and privacy review required before implementation/execution.
- Paper, public benchmark release, larger model sweeps and adaptive stress tracks follow verified evidence and explicit owner scope.

## Open issues to report in every release candidate

Independent blind review, domain-expert review, M19.3 measured results, full revision-bound release acceptance, cross-platform evidence, source archive availability for reproducibility, first-attempt GPU failure accounting, licensing/publication authorization. A completed milestone or clean Git checkout does not close these.

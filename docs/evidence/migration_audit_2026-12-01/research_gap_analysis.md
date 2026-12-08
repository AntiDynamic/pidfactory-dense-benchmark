# PIDFactory research gap analysis

Audit date: 2026-12-01. Labels apply to each claim, not to the project as a whole.

## Evidence status

| Claim | Status | Evidence / limitation |
|---|---|---|
| Development branch matches checkpoint | **VERIFIED** | Git HEAD is exactly `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5`; clean before audit docs. |
| Main generator, typed graph, `legacy_v1`/`expanded_v2`, deterministic rewrites | **VERIFIED** | `domain/`, `tasks.py`, configs/examples and tests are present. Tests were not run in this audit. |
| Graph-first dynamic question generation and executable answer registry | **VERIFIED** | `oracle.py` emits typed `QuestionSpec`; `oracle_registry.py` recomputes by program/arguments from graph. |
| Persisted artifact, geometry, raster and task checks | **VERIFIED** | `validate.py` and `runverifier.py` check graph and saved SVG/PNG bytes, hashes, image properties and oracle/task integrity. These do not independently solve the task from pixels. |
| Question-family balance option | **VERIFIED** | `--balance-families` schedules family targets with fallback. No answer-class/Boolean quotas are present. |
| Historical Boolean balance | **REPORTED** | `VISUAL_REASONING_ANALYSIS.md` reports M14 has 7/8 Boolean answers true. Source dataset is unavailable locally, so not independently recomputed. |
| Language/identifier shortcut screening | **VERIFIED** | `shortcuts.py` screens answer tokens, IDs, the known marker-semantic wording, missing visual-evidence declaration and family-majority baselines. A pass is not proof that image use is necessary. |
| Historical crossing wording leak | **REPORTED** and independently supported by committed code/report | Report says two old crossing prompts named filled-dot while asking connectedness; new template neutralizes marker wording. Old frozen data must remain unchanged. |
| Structural diversity measurement | **VERIFIED** | `diversity.py` separates semantic hash counts, typed graph isomorphism classes and layout-hint proxy; exact isomorphism follows WL prefilter. Prior counts are reported, not regenerated here. |
| Layout-invariant pair construction | **VERIFIED** | Mirrored graph/geometry gets same task semantics; task and pair metadata record equal-answer relation. Pixel-level human invariance is still pending. |
| Topology counterfactual graph flip | **VERIFIED in code; image support pending** | `pairs.py` removes bypass component/edges and checks reachability before/after with independent graph algorithms. It does not establish that a viewer can see the causal difference. |
| Independent human visual answerability | **REPORTED as pending** | Review packs, selected images and blind exporter exist. No completed independent blind review or domain-expert signoff is present in this checkout. |
| M19.1/M19.2 local Qwen inference occurred | **REPORTED** | Detailed results are in docs and include limitations/errors. Raw ignored run outputs and logs are not present on this laptop, so historical records cannot be independently re-scored here. |
| M19.3 image/question-only and graph diagnostic interfaces | **VERIFIED** | `InputCondition`, model request isolation, prompt versions, CLI and evaluator support are implemented; tracked selection has six main tasks plus a mirror. |
| M19.3 matched inference completed | **REPORTED false / not run** | Handoff explicitly says no inference or accuracy measured; no outputs exist. |
| Frozen input hashes in current docs agree with checked tracked bytes | **VERIFIED mismatch** | Observed M19.3 SHA `d694…a067` differs from docs’ `d99…d71f`; M19.2 rotate3 observed `0a4c…da4c` differs from `185f…e7d5` claimed by the comparison report. No edits made. Source manifest and selected PNG hashes cannot be checked because `runs/m14_main42` is absent. |
| Cloud model inference adapter exists | **VERIFIED absent / BLOCKED** | Cloud provider class is a guarded placeholder and raises `live_provider_adapter_unavailable`. No paid call was attempted. |
| Industrial standards compliance | **PROPOSED / unsupported claim** | Engineering reference carefully limits scope; no ISO/ISA/DEXPI certification, design or safety claim is supported. |

## Priority gaps

### P0 — establish reproducibility inputs

The ignored `runs/m14_main42` source run is missing. Its manifest SHA is recorded as `e57f90f32cbab9c58d41c0a7d0fac3881ea4beb7116515a008ba7f4140d2c4dd`; the frozen M19.3 selection records source PNG hashes and task IDs. Without the exact run, Phase 4 cannot verify inputs, image bytes, task answers or pair membership. The M19.3 and M19.2 freeze-file hash discrepancies also need owner review and resolution from original files/commit provenance. Do not edit freezes or substitute a same-seed generation.

Request the original run archive and associated raw M19.1/M19.2 outputs, retry snapshots, logs and runtime provenance from the old laptop. Verify copied bytes against trustworthy original manifests/hashes before use. Keep old model files separate from a future Transformers experiment.

### P0 — baseline and human evidence

This checkout has source and test definitions but Phase 1 did not execute them. Phase 2 must install only the locked project environment and run the documented fast tier, self-test, small offline generation, saved-run validation and deterministic replay; diagnose platform-specific failures without changing the Windows workflow.

An automated graph-to-render validation chain can catch corruption and geometric defects but cannot prove that the PNG supports the answer for an independent viewer. M15 blind review is open. Use answer-blind questions/images, separate the owner key/mapping, collect visible evidence and abstain/illegible labels, freeze reviewer responses before scoring, then report human vs domain-expert review distinctly.

### P1 — benchmark validity and stronger research design

- Balance answer classes within each Boolean family and across the frozen set; verify both true and false instances are feasible. Family balancing alone does not solve this.
- Audit every generated prompt against the answer, graph metadata, identifiers, class priors and semantic marker cues. Run question-only condition empirically, but never use it as proof of visual reasoning without adequate sample size.
- Increase structural variation based on typed topology classes and meaningful process motifs, not tag/ID hashes. Keep controlled generation profiles and holdout splits disjoint by topology where feasible; disclose overlap when not feasible.
- Validate counterfactual effects at three levels: graph oracle flip, changed rendered visual evidence, and independent blind image judgments. For invariants, test answer equality and no incidental changed evidence.
- Expand M19.3 from a small diagnostic to a pre-registered, balanced, held-out study only after the frozen sample succeeds. Report all attempted outcomes, abstentions, errors, pair relations, per-family/class coverage and uncertainty. Do not claim model ranking from tiny samples.

### P1 — model/platform reproducibility

Local 4B inference is blocked by current host memory/GPU. Existing evaluator only has mock and local llama.cpp adapters; cloud is unsupported. A separate cloud Transformers adapter should consume only the safe request contract (PNG bytes when image condition, question, answer schema and fixed generation settings), write raw attempts incrementally, use pinned model/processor/runtime revisions, preserve hashes/configuration and export outputs. Future Hugging Face results must have a distinct experiment ID and output path from GGUF/llama.cpp history. Kaggle/Colab runtime limits and hardware vary; capture actual hardware and memory at each session.

## What can run on this host

The synthetic generator, graph oracle, validators, render QA, diversity analysis, shortcut screening, mock evaluation and report are designed as local Python/offline work and can run on CPU, subject to package/system rendering dependencies and memory/time. No project dependencies are installed in the checkout yet. The historical GGUF Qwen models and current Hugging Face Qwen model weights were not found in checked cache/download/project locations. Real 4B inference is **BLOCKED** on this host’s 7.4 GiB RAM/integrated GPU; revisit only after empirical safe resource assessment, not by downloading weights here.

## Historical artifact classification

- **PRESENT AND VERIFIED:** tracked source code/docs/review bundle/evidence files are present in Git at audited commit. Two computed hashes were compared and found to disagree with protocol docs; files themselves are present and tracked.
- **PRESENT BUT NOT VERIFIED:** tracked M18 sample PNG/SVG, selected review PNGs/contact sheets, review manifests, M19.2/M19.3 frozen selection files, and summary reports. Their existence is verified; not all artifact hashes have an independent trusted checksum. Freeze hash discrepancies are known.
- **REFERENCED BUT MISSING:** ignored `runs/m14_main42` complete graph/task/image/pair/manifest dataset; M19.1 and M19.2 detailed run directories, request logs, telemetry and 4B retry snapshots; historical Qwen GGUF/projector files and llama.cpp binary. Source manifests and PNG hashes are unverified until copied.
- **NOT APPLICABLE:** new-laptop M19.3 predictions (the handoff says they were never run); Qwen Transformers cache and cloud outputs (not yet downloaded/created); paid API/provider outputs.

The audit did not alter or regenerate any historical result.

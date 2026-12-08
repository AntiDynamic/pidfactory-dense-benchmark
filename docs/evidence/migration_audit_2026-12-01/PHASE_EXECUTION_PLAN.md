# PIDFactory phase execution plan after Phase 1

Audit date: 2026-12-01. Planning assumes the user-provided 2026-12-06 submission deadline. The event page currently lists the build phase/submission deadline as December 6 and the Visual Task Factory asks for synthetic images, independently checked answers, frontier multimodal evaluation, visual evidence and error analysis ([event overview](https://hack2skill.com/event/innodata), [Track 2 brief](https://hack2skill.com/event/innodata/?sectionid=6aee18049be15aea6703ac81)). Confirm the team’s actual submission portal/checklist before final packaging.

This is a five-day critical path, not a promise that every research question can be answered rigorously by then. Keep the benchmark’s claims proportional to the evidence. Do not claim a broad model ranking from M19.3’s six main questions or from an incomplete experiment.

## Phase 2 — Baseline tests, deterministic generation and validation

- **Research/engineering question:** Can a clean Linux checkout reproduce a small valid dataset and catch mutations without changing the existing Windows baseline?
- **Already implemented:** Locked Python 3.13 dependencies, CLI doctor/self-test/demo/generate/validate, deterministic hashes, test tiers, graph/oracle/render validation and saved-byte verifier.
- **Develop:** Only fixes needed to make baseline behavior work on this host; document platform-specific failures before changing shared behavior. Preserve PowerShell runner and Windows config.
- **Dependencies:** Python 3.13 and uv are present; project/system rendering requirements may need installation. `runs/` is absent; use a new unique directory.
- **Likely files:** Possibly `docs/evidence/<new-run>/`; if a defect is proven, narrowly relevant `src/pidfactory/`, tests and Linux-specific launcher/docs. Do not edit historical evidence.
- **Required checks:** Locked sync; Ruff check/format, mypy, fast pytest; CLI doctor/self-test; small offline demo and independent validate; second seed replay compared by manifest semantic/render/task hashes; selected negative saved-run mutation test. Report commands and actual outcomes.
- **Evidence:** Environment and dependency versions; command/exit/time; fresh run manifest, tasks, graphs, SVG/PNG, validations, validation report, hashes and replay comparison; test summary.
- **Acceptance:** Clean run generates and validates saved bytes; deterministic replay matches promised hashes; no test is represented as run unless executed; Windows workflow remains present and unmodified.
- **Risk:** Medium (Linux rendering/system library differences; previously reported Windows-specific evidence is not a Linux result).
- **Fallback:** If locked install/render fails, capture minimal error and missing system dependency, do not modify dependency lock without evidence; retain source checkout and report Phase 2 blocked at the affected gate.

## Phase 3 — Kaggle/Colab infrastructure and Transformers adapter

- **Research/engineering question:** Can the same frozen question/image/schema contract be run safely with Qwen3-VL-4B-Instruct in a cloud GPU session with raw, resumable and reproducible outputs?
- **Already implemented:** `ModelFacingRequest` has image/question/graph conditions; local llama.cpp adapter, JSON scalar response schema, prompt hashes, image hash checks, append-safe responses, resume/retry and scoring exist. The live cloud adapter deliberately fails closed.
- **Develop:** A new, isolated Transformers adapter/runner (or notebook entry point), serialization/download/upload path, GPU/memory preflight, pinned dependencies/model revision, JSON response parsing and output manifest. Keep `LIVE`/paid APIs out of scope. Test mock/unit and a tiny non-benchmark smoke before evaluation. Distinguish actual Transformers BF16/FP16 weights and runtime from historical GGUF Q4_K_M.
- **Dependencies:** Current official Qwen3-VL docs use `transformers`, `torch`, `AutoProcessor` and `Qwen3VLForConditionalGeneration`; `accelerate` is useful for `device_map="auto"`, and `safetensors`, `huggingface_hub`, Pillow and a compatible CUDA/PyTorch wheel are needed for a reproducible image path. Pin tested versions after choosing the actual notebook GPU image. Qwen’s current official quickstart documents the processor/chat-template/generate flow ([model card](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct), [Transformers Qwen3-VL docs](https://huggingface.co/docs/transformers/model_doc/qwen3_vl)). Do not add these heavy inference packages to base project dependencies; use a separate requirements/lock file or notebook environment.
- **Likely files:** `src/pidfactory/transformers_vlm.py` or equivalent; `scripts/run_transformers_eval.py` or notebook; isolated `requirements-cloud.txt`/lock; tests/unit for request parity, no answer leakage, parser, hash and resume; docs/evidence for the new adapter and runbook. No credentials in source.
- **Required checks:** Assert exact condition payloads; verify image bytes/hash; output schema; deterministic generation args; per-item write+resume; model revision/license and weight SHA; CUDA visible; fit model and image path with safe memory headroom; request contains no graph/key except explicitly separate graph diagnostic; image-question and question-only prompt versions match.
- **Evidence:** Environment/container image, GPU model/memory, Python/CUDA/PyTorch/Transformers versions, model commit/revision/license/precision and hashes, full config/frozen input, raw response/error records, memory before/during/after, output artifact hashes and exact command/notebook version.
- **Acceptance:** One disposable smoke request from an explicitly non-scored sample works on accelerator, returns parseable schema, artifacts survive session export, and resume rejects changed inputs. No benchmark score is reported from smoke.
- **Risk:** High (5-day timeline, GPU availability, package/API compatibility, model memory, cloud egress/session limits and artifact persistence).
- **Fallback:** Kaggle versioned Notebook with GPU if available; otherwise Colab accelerator if already usable. If no safe GPU/time, ship the already-working local results with a transparent M19.3-not-run status; no CPU loading of 4B on this 7.4 GiB host.

## Phase 4 — Execute the frozen M19.3 comparison

- **Research question:** On the same six task questions plus one layout variant, how do predictions change when the validated image is removed, holding question/schema/prompt/model/settings fixed?
- **Already implemented:** M19.3 contract has `IMAGE_QUESTION`, `QUESTION_ONLY`, optional `GRAPH_QUESTION`; frozen IDs and image/input hashes are committed. Handoff says no inference occurred.
- **Develop/do:** First recover exact `runs/m14_main42` and original local GGUF model/projector/runtime artifacts if reproducing the frozen llama.cpp experiment. Verify source manifest, every selected PNG, frozen-input file and model/projector hashes before running. The checked freeze hash conflicts with docs and source run is missing. Run both conditions separately, preserve each response and errors, compare coverage, answer states and layout consistency. Do not overwrite M19.1/M19.2 or call a HF run equivalent to GGUF.
- **Dependencies:** Exact M14 run; verified source/frozen hashes; historical GGUF model and projector, compatible llama.cpp runtime, GPU/backend and sufficient memory. Existing laptop does not meet the local inference profile. Cloud Transformers is a distinct model/runtime/precision condition and must receive a new experiment ID/freeze, even if the selected questions are reused.
- **Likely files:** New ignored run directories or cloud output location; a new dated evidence report under `docs/evidence/`; only adapter code if Phase 3 is authorized. Never edit existing freeze/report or raw history.
- **Required checks:** Validate original saved run; verify all source PNG SHA and task IDs; compare condition-specific payload hashes; ensure no image field for question-only and no answer/graph; audit exact image/question prompts; score all completed, abstain, invalid, errors and not-run; check matched pair relation. Keep graph diagnostic separate.
- **Evidence:** Frozen-input and source manifest hashes; model/runtime/precision; raw responses, failures and retries; metrics and pair metrics; memory/compute telemetry; before/after artifacts and report limitations.
- **Acceptance:** Exact M19.3 can be reproduced only if original source/model/hash identities match. Both conditions complete or explicitly partial; all outputs preserved; no unsupported statistical/capability conclusion from n=6.
- **Risk:** Critical/blocking because original run is absent, freeze hashes disagree with docs, and old GPU runtime/assets are absent.
- **Fallback:** Mark exact experiment blocked. If a new Transformers experiment proceeds after Phase 3, clearly label it as a new changed-runtime experiment; do not close the exact frozen M19.3 gate.

## Phase 5 — Rendered-image verification and blind review

- **Research question:** Can an independent reviewer answer each question from the delivered PNG alone, cite the visible evidence and identify ambiguous/illegible items?
- **Already implemented:** Review-pack generation, native PNGs, objective raster measurements, answer-bearing owner audit exports, neutral blind export with private mapping and image hashes. Handoff says independent review is pending.
- **Develop/do:** Prepare a fresh review package from an exact validated recovered or newly frozen run. Give a reviewer only neutral image/question records; keep mapping, graphs, answers, pair identity and earlier answer-bearing notes private. Collect answers, evidence locations, confidence and abstain/illegible/ambiguous reasons before joining the key. Include true/false counterexamples and pair members without revealing relationships.
- **Dependencies:** Validated exact source run and PNGs; independent reviewer(s), ideally an image-capable visual reviewer plus process-domain expert for domain plausibility; secure owner-only map.
- **Likely files:** New review export and reviewer responses in private storage; sanitized aggregate report/evidence under a new date directory; possibly no source changes.
- **Required checks:** Compare reviewer payload PNG hashes; verify answers withheld; native-size review; freeze responses before scoring; report agreement/disagreement, answerability, legibility, rationale and adjudication. Separate human, domain and automated evidence.
- **Evidence:** Reviewer protocol/version, record hashes, review completion counts, blinded responses, key-join script/results, disagreement/adjudication log, consent/role descriptors without unnecessary personal data.
- **Acceptance:** Independent answerability is measured and all ambiguous cases remain visible; no claim of blind review unless reviewer was isolated from keys/prior cues.
- **Risk:** High (reviewer availability, especially before deadline).
- **Fallback:** Have team members review disjoint assignments with disclosed limitations; if no independent reviewer is available, report automated evidence only and keep human-review gate open.

## Phase 6 — Controlled PATH/BYPASS generation, answer balancing and counterfactual strengthening

- **Research question:** Can generation deliberately produce matched positive/negative reachability and bypass cases whose only controlled topology change flips the executable answer and visibly changes the image?
- **Already implemented:** Typed patterns/rewrites, some positive/negative choices in direct/path/bypass question generators, family quotas, topology-pair graph mutation and equality/flip metadata. No class-level Boolean quota or validated PATH/BYPASS release split is established.
- **Develop:** Specify PATH and BYPASS semantics explicitly; guarantee/report answer-class targets where feasible; track rejection/yield; make prompts neutral; use counterexample templates; measure topology classes and split leakage; validate rendered pair differences and visual answerability. Keep legacy profiles/frozen artifacts intact.
- **Dependencies:** Phase 2 baseline; Phase 5 review results; bounded generation budget and a predeclared sample/split protocol.
- **Likely files:** `domain/family_quota.py`, `oracle.py`, `tasks.py`, `pairs.py`, `shortcuts.py`, `diversity.py`, config/schema, tests and versioned dataset/evidence docs.
- **Required checks:** Unit/property tests for class quotas and deterministic replay; graph-level independent oracle checks; saved-run negative tests; per-family/per-answer counts; exact typed-isomorphism overlap analysis; image-level paired review on native PNGs; shortcut/no-image baseline.
- **Evidence:** Config/seeds, accepted/rejected counts and reasons, class/topology diversity, answer distribution, pair graph diff and answer flip, rendered diff/review records, hashes and run verifier report.
- **Acceptance:** Balanced target met or documented infeasibility; no split contamination; graph answers recompute; counterfactual answer flips; invariant answer preserved; visual changes are readable to blind reviewers.
- **Risk:** High; topology variety and quota feasibility may reduce yield, and current clock is short.
- **Fallback:** Use a small, clearly developmental balanced slice and retain incomplete/low-yield counts; do not describe generated graphs as validated image tasks.

## Phase 7 — Frozen benchmark evaluation with real multimodal models

- **Research question:** Which visual reasoning failures (topology, direction, instrument/control edge type, localization, count, pair invariance/counterfactual sensitivity) occur under controlled model inputs, beyond text-only priors?
- **Already implemented:** Local llama.cpp adapter and historic M19.1/M19.2 reports; M19.3 request/condition contract; typed response scoring; paired scoring and resumable records. Cloud Transformers adapter is not implemented.
- **Develop/do:** Choose task sample, model/revision and primary conditions before running. Use image-question vs question-only; graph-question stays diagnostic and separate. Evaluate only validated, human-reviewed items; preserve all errors and abstentions. Freeze dev/holdout before observing model outputs. If comparing GGUF llama.cpp to HF Transformers, treat them as distinct conditions and report quantization/backend/precision.
- **Dependencies:** Phases 2–6; model adapter, approved compute/account/quota, model license and selected weights; complete artifact provenance; defined compute budget.
- **Likely files:** New adapter/evaluation scripts, tests, dated frozen manifest and new run outputs/reports. Do not alter old output directories or docs’ historical scores.
- **Required checks:** Model-facing payload review; hash/manifest validation; parser/scorer unit tests; resume and fault injection; GPU/memory monitoring; condition isolation; denominators, family/class coverage, paired metrics, uncertainty; no holdout tuning.
- **Evidence:** Frozen dataset, model and preprocessing identity; cloud notebook/container revision; exact prompt/config; raw predictions/failures; resource use; pair and per-family scores; uncertainty and limitations; artifact checksums.
- **Acceptance:** Every scored row maps to a validated image/question and exact model condition; all attempts/states reported; primary hypotheses and limits stated; no claim from mock outputs or tiny underpowered sample.
- **Risk:** Critical (availability and enough time to run, review and repeat).
- **Fallback:** One Qwen3-VL-4B model/one frozen modest dataset is enough for a transparent demonstration; report M19.1/M19.2 as historical docs-only evidence on this machine unless raw artifacts are restored. Do not add a leaderboard sweep.

## Phase 8 — Research analysis, docs, release and submission

- **Research question:** What does the benchmark actually establish, what model failures are supported by evidence, and can a reviewer reproduce the submitted demo?
- **Already implemented:** Static report/export, manifest/hash validation, engineering scope/standards caveats, CI, issue/PR templates, submission-oriented project description; repository license metadata is proprietary and publication needs owner approval.
- **Develop:** Analyze error categories with examples from real responses; report sample and denominator limits; assemble validated demo tasks, clean launch instructions, exact hardware/resource assumptions, method, limitations and phase status. Check official portal checklist, team requirements and artifact constraints. Obtain approval for public release/license. Make no standards-conformance claims.
- **Dependencies:** Whatever gates are honestly closed from Phases 2–7; clean candidate commit and review; actual portal access and owner publication decision.
- **Likely files:** `README.md`, research/method/results docs and sanitized selected evidence; candidate report/artifacts in a new directory; license/publication docs only after decision.
- **Required checks:** Reproduce clean demo; verify all included hashes and links; rerun relevant release checks at candidate SHA; inspect export for secrets, hidden answer keys and unnecessary model/data payloads; confirm reviewer-facing package has no owner mapping; confirm submission portal accepts format/size.
- **Evidence:** Candidate SHA, commands/CI results, demo manifest and checksums, report/figures, limitations, dataset card/methodology and portal submission confirmation (only after actual submission).
- **Acceptance:** Clean reproducible demo; results directly trace to raw evidence; limitations and incomplete phases explicit; no credentials/private mapping; owner has approved publication and license; submission checklist complete.
- **Risk:** High if results or blind review remain incomplete; moderate for engineering packaging.
- **Fallback:** Submit an honest engineering prototype and small verified demonstration with M19.3 status explicitly “not run/blocked” if needed. Do not imply incomplete experiments ran.

## Recommended deadline triage

1. **Dec 1:** Phase 2 baseline and request/transfer exact old artifacts; resolve freeze SHA discrepancies against original source.
2. **Dec 2:** Choose cloud GPU based on actual account quota and run a tiny Transformers smoke only after Phase 3 adapter and payload review. Keep model files/output outside Git.
3. **Dec 3:** If exact M19.3 inputs and historical runtime are recovered, attempt the frozen run under its exact condition; otherwise run a separately frozen HF experiment and label it separately.
4. **Dec 4:** Complete blind image review of the selected submission sample and fix only newly identified items in a new versioned dataset.
5. **Dec 5:** Freeze/report only supported results; build and validate demo, submission narrative and evidence manifest.
6. **Dec 6:** Confirm actual portal checklist and submit with time buffer. Any unavailable review, baseline or model result stays explicitly open.

The dates above are a proposed critical path. Reprioritize if the official portal differs or reviewers/compute are unavailable. Do not compress a large scientific study into the deadline by removing controls; submit a narrower, defensible result.

## Cloud inference recommendation

Use **Kaggle first if the account currently has GPU quota and the notebook session can be started immediately**: its official docs describe versioned notebook runs and commonly listed GPU/RAM/session resources, but resource availability/quotas are account- and time-dependent ([Kaggle notebooks docs](https://www.kaggle.com/docs/notebooks)). Use **Colab if the user already has a working accelerator entitlement or can launch a suitable GPU sooner**; its official FAQ says GPU types, quota and session limits vary dynamically and are not guaranteed ([Colab FAQ](https://research.google.com/colaboratory/faq.html)). For a five-day deadline, choose the service with a confirmed usable GPU and dependable output export now, rather than spending time optimizing for a nominally better GPU.

Architecture: validate a source run locally; export a minimal model-safe package with opaque IDs, PNG bytes and question/answer type only; never include graphs, answers, oracle programs or source mapping in the inference input. In cloud, pin notebook image, Python/CUDA/PyTorch/Transformers, Qwen commit, dtype, processor config and generation settings; load `Qwen/Qwen3-VL-4B-Instruct` through `AutoProcessor` and `Qwen3VLForConditionalGeneration`, apply the same versioned chat prompt, generate the scalar JSON response, append raw response/error immediately, and export frozen input, model provenance, telemetry, output hashes and raw results. Keep the scorer/key local; validate and score exported results locally. Do not store model weights in Git; use provider cache or private, access-controlled storage. Do not persist personal access tokens in notebook source/output. Use revision-pinned model downloads and keep GGUF/llama.cpp and HF Transformers results in separate run roots, manifests and reports.

Historical M19.3 is specifically frozen for Qwen3-VL-4B GGUF Q4_K_M + Q8_0 projector and Vulkan settings. A Hugging Face safetensors/Transformers run is a changed model packaging, precision/runtime and backend condition; it cannot silently inherit the historical M19.3 label or replace its missing results.

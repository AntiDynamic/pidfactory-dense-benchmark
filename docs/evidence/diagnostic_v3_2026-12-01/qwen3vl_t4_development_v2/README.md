# Qwen3-VL T4 development evaluation v2

**Status:** exploratory development results; independent blind review is pending. These are genuine model outputs, not synthetic scorer fixtures. The 24 items per condition are four intervention families and must not be treated as 24 independent graph families.

## Run identity and reproducibility

- Inference runner: `scripts/run_qwen3vl_family_eval.py`, source commit `0b167e3fd35200896a1bcc6fa044dcf8052f0b26`, prompt version `pidfactory_boolean_json_v2`.
- Input bundle SHA-256: `95cc8fc60d9ad5892b62003a942ada9ecf7a0e568d50d2e0cef14a47e456548e`.
- Each condition contains 24 requests; request-order hashes are recorded in `runtime_summary.json`.
- Runtime: Colab Tesla T4, 15,637,086,208 bytes GPU memory; Python 3.13.16; PyTorch 2.14.1+cu130; Transformers 4.57.1; Accelerate 1.10.1; safetensors 0.6.2.
- Models: Qwen/Qwen3-VL-2B-Instruct revision `89644892e4d85e24eaac8bacfd4f463576704203`; Qwen/Qwen3-VL-4B-Instruct revision `ebb281ec70b05090aa6165b016eac8ec08e71b17`.
- FP16, SDPA, no quantization, deterministic decoding (`do_sample=false`, 64 new-token maximum), image processor ceiling 1,048,576 pixels. Requests ran independently and in package order, with 2B then 4B.
- The private owner key was kept local and is not included here. Package hash validation passed before inference.

## Results

Strict accuracy treats schema-invalid responses and abstentions as unanswered/incorrect for assigned-task accuracy. The supplementary semantic score accepts only an exact parsed JSON string value `"true"` or `"false"` from a response otherwise marked invalid; the raw response and protocol violation remain unchanged. This sensitivity analysis does not replace strict scoring.

| Model | Condition | Strict assigned accuracy | Strict coverage | Supplementary semantic accuracy | Appropriate abstentions | Response status counts |
|---|---|---:|---:|---:|---:|---|
| Qwen3-VL-2B-Instruct | graph_question | 12/24 (50.0%) | 24/24 (100.0%) | 12/24 (50.0%) | 0/24 | `{'ok': 24}` |
| Qwen3-VL-2B-Instruct | image_question | 0/24 (0.0%) | 0/24 (0.0%) | 12/24 (50.0%) | 0/24 | `{'invalid_response': 24}` |
| Qwen3-VL-2B-Instruct | question_only | 0/24 (0.0%) | 0/24 (0.0%) | 14/24 (58.3%) | 0/24 | `{'invalid_response': 24}` |
| Qwen3-VL-4B-Instruct | graph_question | 12/24 (50.0%) | 24/24 (100.0%) | 12/24 (50.0%) | 0/24 | `{'ok': 24}` |
| Qwen3-VL-4B-Instruct | image_question | 12/24 (50.0%) | 24/24 (100.0%) | 12/24 (50.0%) | 0/24 | `{'ok': 24}` |
| Qwen3-VL-4B-Instruct | question_only | 0/24 (0.0%) | 0/24 (0.0%) | 0/24 (0.0%) | 24/24 | `{'abstain': 24}` |

The machine-readable family scores and chart are `summary.json`, `accuracy.svg`, and the per-condition `*_strict_score.json` / `*_semantic_sensitivity.json` files. All 24 question-only requests are underdetermined: each exact question text occurs with both true and false reference answers across intervention variants.

## Observed behavior

- On image and textual-graph conditions, both models answered **true for every item**. The reference set is balanced at 12 true and 12 false overall, so this all-true response pattern scores 12/24 (50%) and gets no complete family correct. It has zero exact dependency-pattern matches across the four families. This is behavioral resemblance to an always-true strategy, not evidence of the models' internal reasoning.
- Qwen3-VL-2B emitted quoted Boolean strings (`"true"` or `"false"`) for all 24 image and all 24 question-only requests, despite the prompt requiring JSON Boolean literals. Strict parsing therefore marks these 48 outputs invalid. The supplementary semantic score reports their unambiguous content separately while preserving the protocol failures. In the image condition it chose `"true"` for all 24; in question-only it selected a constant Boolean per repeated question group.
- Qwen3-VL-2B question-only output matched each repeated question group's majority-answer response exactly (14/24 semantic score). This is an answer-prior behavior on an underdetermined condition, not visual reasoning. Because each repeated group uses one endpoint-tag pair, this design cannot distinguish question-conditioned from tag-conditioned priors.
- Qwen3-VL-4B abstained on all 24 question-only requests; every abstention was appropriate because the same exact question has both true and false reference answers across hidden intervention states. Its image and graph conditions produced valid Boolean outputs but the same all-true pattern. Qwen3-VL-2B did not abstain and selected the repeated question groups' majority-answer pattern.
- No image/graph aggregate accuracy difference was observed here. This does not establish equivalence: there are only four underlying families, and the model response pattern is highly degenerate. False-reference examples contain reversed directed edges, yet both models still answer true in image and graph-text conditions. This behavior is consistent with direction-insensitive reachability or a yes prior; because it persists with explicit graph text, raster perception alone cannot explain it.
- Across image and graph conditions, strict family scoring found 0/14 pivotal intervention comparisons fully correct for both models. Their all-true answers were consistent on all 18 answer-preserving comparisons, but both answers were correct on only 9/18. Consistency alone therefore overstates success.
- For image inputs, native dimensions were 1800×1100. The processor supplied a 1280×800 image (1,024,000 pixels; 51.7% of native pixel area), represented by 1,000 estimated visual tokens. Resolution sensitivity has not yet been measured.
- There were 0 request/runtime errors across the 144 full requests. Mean per-request latency and peak allocated GPU memory are recorded in `runtime_summary.json` and individual predictions.

## Failure examples

`failure_atlas/` contains one false-reference image per intervention-family type. In all four, both models answered true in the image condition (Qwen3-VL-2B's quoted values are shown as raw outputs and remain protocol-invalid). `failure_atlas.json` records exact question text and outputs. These examples illustrate failure to distinguish states in this development package; they do not support a broad model-capability claim.

## Limitations and next steps

- Blind human answerability review is pending; this is not an independently validated benchmark.
- The four graph families are the experimental units; 24 variants do not provide 24 independent structural samples.
- The all-true response strategy prevents interpreting the 50% image/graph score as evidence of route understanding.
- The question-only condition is deliberately underdetermined; preserve that interpretation and report appropriate abstention separately. The 2B output pattern follows each repeated question group's mode, but this small design cannot distinguish text-prior from endpoint-tag prior.
- Run a separately versioned output-format pilot for 2B before any future comparison requiring strict schema compliance. Do not overwrite these first-attempt records. Keep appropriate abstention distinct from answer accuracy in question-only analysis.
- Add local arrow/upstream/downstream probes to distinguish arrow recognition from multi-edge directed traversal; the present image and graph results both fail the false cases. Run a predeclared resolution-sensitivity subset only after confirming image-processing controls; do not tune the final holdout from these development errors.
- Do not use these outputs to claim causal localization of model failures or generalize beyond these models, prompts, and four families.

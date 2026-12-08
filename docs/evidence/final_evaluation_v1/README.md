# PIDFactory evaluation handoff v1

This folder separates the primary set, controlled diagnostic tasks, and new
industrial-CAD probe. Genuine Qwen3-VL-2B-Instruct, InternVL3.5-8B and
SmolVLM2-2.2B scores are available for the primary set; supplementary packages
have no new scores.

## Primary benchmark

`primary/` contains 64 answer-free image-question requests: 8 for each of 8
source capability labels, one unique image per request, and 48 development / 16
holdout records. The source split is preserved. The 16-item holdout is small,
and the source dataset has typed-topology overlap across splits; do not claim
unseen-topology generalization. The selected capability groups include symbol
recognition, tag grounding, direct and directional connectivity, branching,
constrained reachability, crossings, and measurement/control association.

The primary set comes from the foundational benchmark, not a newly human-
validated final test set. It intentionally excludes the paired layout images.
The complete 96-task source remains at
`docs/evidence/research_v4_common_development_20261203/`.

Run checksums from the primary package directory and create an inference ZIP
from its model-facing allowlist only. The prepared ZIP is
`primary64_model_inputs.zip`; its request hash is recorded in `primary/manifest.json`.

## Supplementary packages

- `docs/evidence/advanced_diagnostic_v1/` contains the existing 63-request
  advanced suite, including direction interventions, route-selected
  instrumentation, multi-constraint routes, and finite evidence-sufficiency
  cases. Its family groupings and limitations are in its README and manifest.
- `cad_style_controls_frozen/` contains 22 answer-free requests representing
  11 validated pairs of the same question and graph in `benchmark_clean` and
  `industrial_cad`. These are paired appearance controls, not independent
  diagrams. Send only the allowlisted files in that folder's manifest.
- `industrial_cad_probe/` contains one answer-free request for the new
  24-component industrial-CAD candidate. It is supplementary, not part of the
  balanced primary score.
- `cad_style_controls_frozen_contact_sheet.png` is a human-facing comparison;
  do not include it in model inputs.

## Response collection and import

The primary and CAD packages share a response format. Submit each request's
PNG and prompt, followed by `response_instruction`. Preserve the opaque
`request_id`. Return JSONL records with `request_id`, `raw_response`, and
optionally `status` plus `runtime_metadata`.

Score primary responses:

```bash
uv run python scripts/score_final_evaluation_v1.py \
  --package docs/evidence/final_evaluation_v1/primary \
  --owner-key runs/final_evaluation_v1_owner_key.private.json \
  --responses runs/final_evaluation_v1/MODEL_ID_responses.jsonl \
  --model-id MODEL_ID \
  --out runs/final_evaluation_v1/MODEL_ID_primary64
```

Score the CAD appearance controls or single CAD probe by changing `--package`
and `--owner-key` to the private key path recorded in the corresponding local
handoff. Missing output and infrastructure failures receive no correctness
credit. The scorer retains raw responses and separates strict from semantic
correctness. Keep all `runs/*owner_key.private.json` files outside model inputs
and out of Git.

## Completed primary inference

Qwen3-VL-2B-Instruct was run on an authorized Colab CPU session using its
pinned registry revision, Transformers 4.57.1, float32, 1,048,576 maximum
processor pixels, deterministic generation, and a 48-token output cap. CUDA is
unavailable; the runtime had 2 CPU cores and approximately 12.6 GB available
RAM. Raw responses were appended and fsynced after each request. All 64 request
IDs and runtime metadata are archived locally. Historical six-model
evaluations remain separate.

All three primary runs completed with 64/64 successful responses. Qwen3-VL-2B
scored 40/64 semantically (strict 40/64); InternVL3.5-8B scored 47/64 (strict
43/64); SmolVLM2-2.2B scored 27/64 (strict 20/64). The detailed comparison,
capability scores, preprocessing and limitations are in
`multi_model_primary64_comparison.md`; Qwen's individual report is
`qwen3vl2b_primary64_results.md`. Reproduction commands and hashes are in
`../FINAL_EVALUATION_RUN_LOG.md`. This is a small pilot comparison, not a
stable multi-model ranking.

## CAD-generation evidence

The newly generated image remains at
`docs/evidence/industrial_capability_v2_gallery/industrial_cad_seed620/` with
its graph, oracle recomputation, and six saved-artifact validation reports.
The deterministic CAD redraft candidate pool accepted 11/16 images (68.8%) in
23.274 seconds; these were appearance variants of existing graphs, not 11 new
process structures. Five candidates were rejected, primarily for canvas
clipping; one crossing candidate also had unintended contacts. The actual
accepted patterns and exact validation records are kept separately from model
requests. New model responses are not yet available for the CAD probe or style
controls.

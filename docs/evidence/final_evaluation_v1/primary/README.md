# PIDFactory primary evaluation package v1

This answer-free package contains 64 image-question requests, with 8 tasks per primary capability. It uses one unique image per request and carries forward the source dataset's development/holdout grouping (6/2 per capability). Where a selected source item belongs to a layout family, only its base image is included; the paired counterpart remains outside this independent-image package. The source holdout is small and shares some typed topology classes with development; this is not an unseen-topology generalization claim.

## Model input

Send each row in `requests.jsonl` with the referenced PNG and `prompt`, followed by `response_instruction`. Do not send owner keys or source artifacts. Preserve the opaque `request_id`. The request and image hashes are provided for integrity checks.

## Response import

Create a JSONL file with one record per request: `request_id`, `raw_response`, and optionally `status` (`ok` or an infrastructure error) plus `runtime_metadata`. Run `uv run python scripts/score_final_evaluation_v1.py --responses responses.jsonl --model-id MODEL_ID --out runs/final_evaluation_v1/MODEL_ID`. Missing or failed requests receive no correctness credit. Raw responses are retained in the score output.

## Private references

The answer mapping and per-request capability/split metadata are stored outside this package at `runs/final_evaluation_v1_owner_key.private.json`. Keep it private and never upload it with model inputs.

The 63-record matched/advanced package remains separate at `docs/evidence/advanced_diagnostic_v1/`. The new industrial CAD image and style-representation pairs are supplemental probes, not part of the primary 64.

# Matched counterfactual v2: shuffled inference package

This package preserves the frozen 16-pair/64-request matched-v2 experiment. Request rows are deterministically shuffled with seed `7301` and both request and task identifiers are opaque derived IDs. The pair map and answer key are excluded from this directory and saved only to the local private owner key under `runs/`. The image bytes and question semantics are unchanged.

This is a prepared workload, not an inference result; no new model requests have been submitted from this package. The earlier one-pair CPU smoke artifacts remain separate.

`manifest.json` records the source request-manifest hash and the hash of this shuffled request file. Rebuild with `uv run python scripts/prepare_matched_v2_shuffled_package.py`. The script refuses to overwrite existing artifacts.

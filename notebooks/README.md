# Cloud inference notebooks

`pidfactory_internvl35_kaggle_eval.ipynb` is the Kaggle entry point for the pinned InternVL3.5-8B adapter. It reads the answer-free frozen inference bundle from the configured private Kaggle dataset and writes raw JSONL responses incrementally.

The notebook sets `PIDFACTORY_REQUEST_LIMIT` to `0` for all 24 requests per condition. Change it to a positive integer for a smaller smoke run. It never needs or uploads the private owner key.

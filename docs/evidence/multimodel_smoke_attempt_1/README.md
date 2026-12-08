# Multi-architecture inference smoke attempt 1

This directory preserves the first genuine Kaggle inference outputs for the frozen 24-item family package. The kernel ran on two Tesla T4 devices with Transformers 4.57.1 and Python 3.13.16. It selected one request from each evidence condition per model, for six requests total.

## Results

- SmolVLM2 2.2B loaded at revision `be92141c8d0ceb98596a923c308ac2bbb4a7c466`, processed the image input at native size 1800 × 1100 into a 13-tile tensor, and returned raw outputs. Its image and graph-condition answers were semantically phrased but invalid under the frozen strict JSON response schema; its question-only output was a valid abstention.
- Phi-3.5 Vision loaded at revision `12b77fb40b63a2c73c68243d3f767aab688a1b2a`; its processor produced two 336 × 336 crops for the image request. All three requests failed before generation because the pinned publisher code expects the removed Transformers `Cache.seen_tokens` attribute.

The worker returned normally because it records per-request failures rather than dropping them. This is an adapter qualification failure for Phi, not a model-performance result. Smol outputs are real model responses and are retained as both raw and strict-normalized records. This smoke sample is too small to support performance claims.

`kaggle_runtime.json`, per-condition JSONL files, request metadata, and the worker summary are retained. The dataset contains no private owner key or reference answers.

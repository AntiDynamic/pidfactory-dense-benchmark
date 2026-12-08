# Multi-architecture smoke attempt 4

The Kaggle worker ran on two Tesla T4 GPUs. Phi-3.5 Vision at revision `12b77fb40b63a2c73c68243d3f767aab688a1b2a` now loads and generates valid strict JSON outputs in all three evidence conditions after adding read-only compatibility aliases for the older cache methods used by the pinned publisher implementation. Its image input produced two 336 × 336 crops. The one sampled request per condition returned `false` in all conditions; this is only a smoke, not a performance result (1 response of 24 assigned per condition).

Qwen3-VL-8B-Instruct did not reach generation. Revision `e766c28504dddf1cea2e8d0ab62072b98f19a5cf` lacked `preprocessor_config.json`, so processor initialization failed. The current official model card documents Transformers loading and the current immutable revision contains `preprocessor_config.json`; the registry has been updated to that revision for the next smoke.

The raw Phi responses, per-condition metadata, full model-loading error log, and worker summary are preserved. No incorrect response was retried. The answer key remained local.

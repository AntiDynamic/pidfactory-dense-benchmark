# Multi-architecture inference smoke attempt 2

Kaggle ran one request in each condition for SmolVLM2 and Phi-3.5 Vision on two Tesla T4 devices. The `Cache.seen_tokens` compatibility alias removed the first Phi failure, but its next request exposed a second removed cache API (`get_max_length`), so Phi still produced no generated response in this attempt. SmolVLM2 again processed the image and emitted real raw text; one response parsed under the strict schema and two did not.

The three requests per model and their per-request records are preserved. The complete package has 24 requests per condition, so this is a smoke run only. The worker bundle has since received an additional cache compatibility alias and retains the same frozen request hashes.

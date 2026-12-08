# Matched-v2 Colab adapter schema failure

This preserves the first two requests from a real CPU Colab smoke (Qwen3-VL-2B-Instruct, revision `89644892e4d85e24eaac8bacfd4f463576704203`, Transformers 4.57.1, PyTorch 2.14.1+cpu, FP32). Both requests failed in the local adapter after the generation call because it indexed the optional `choice_map` field for a plain YES/NO request. The adapter recorded empty `raw_response` values; if generation had already produced text, that text was lost. These records are infrastructure/parser failures, not model answers, and are not scored.

The image request records a native image size of 2500×1400 and processor grid `[[1, 46, 84]]` (pixel-values shape `[3864, 1536]`); its elapsed time through the failure was 150.9 seconds. The question-only request failed after 4.4 seconds. The faulty attempt is preserved and will not be counted as model evaluation. The same two requests may be rerun after the adapter fix because neither yielded a recoverable prediction.

The request subset and image are answer-free. No private owner key was uploaded or committed.

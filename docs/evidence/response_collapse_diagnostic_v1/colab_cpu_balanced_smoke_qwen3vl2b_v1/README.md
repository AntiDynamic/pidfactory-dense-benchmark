# Qwen3-VL-2B matched arrow-direction smoke

Eight genuine independent requests were run in a free Colab CPU runtime using the pinned model revision and Transformers version recorded in `metadata.json`. This set contains two frozen tasks (one reference-positive and one reference-negative) under image, directed-edge-list, adjacency-list and typed-graph evidence.

The model returned the correct semantic answer on all 8 requests (4/4 per representation). The two image responses used Markdown code fences around JSON, so they fail the exact JSON-only response contract; strict correctness is 6/8 while semantic correctness is 8/8. Raw outputs and request IDs are preserved in `predictions.jsonl`. The private owner key was used locally only after inference.

This is a two-task smoke probe, not a broad accuracy estimate. It shows that Qwen3-VL-2B can distinguish this elementary arrow-direction positive/negative pair in this run; it does not identify why the earlier intervention-family tasks produced response collapse. CPU latency is not comparable to the earlier GPU evaluation.

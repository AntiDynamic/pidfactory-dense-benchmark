# Matched counterfactual image pair: Colab CPU smoke

This archive contains one complete answer-changing pair from `response_collapse_matched_v2`. The question, visible identifiers, equipment and layout are held fixed; one process-edge direction is reversed. The pair’s oracle answers differ.

Qwen3-VL-2B-Instruct returned `YES` on both images. Both outputs were strictly valid, but only one was correct (1/2 item accuracy). It did not change its response under this single answer-changing intervention (0/1 pivotal comparisons). This is a one-pair smoke observation, not a performance estimate and not evidence about the model’s internal reasoning.

## Execution

Both runs used the same pinned model revision `89644892e4d85e24eaac8bacfd4f463576704203`, CPU FP32, Transformers 4.57.1, PyTorch 2.14.1+cpu, greedy decoding, 64 maximum new tokens, and a 1,048,576-pixel processor maximum. They ran in separate Colab CPU sessions (`run-4a9956` and `run-b3dbb9`), each loading the same public checkpoint. Per-request metadata and raw responses are preserved. Native images are 2500 × 1400; processor grid was `[[1, 46, 84]]`.

- `requests.jsonl`: answer-free model requests with exact fingerprints.
- `raw_predictions.jsonl`: unmodified per-request outputs and processing metadata.
- `runtime_records.jsonl`: run metadata from each Colab session.
- `images/`: exact input PNGs.
- `summary.json`: aggregate score and intervention comparison without the private answer key.

The question-only comparison for the first state is archived in the separate `response_collapse_matched_v2_colab_cpu_smoke_v1` directory. The earlier parser failure is archived separately and is not counted as a prediction.

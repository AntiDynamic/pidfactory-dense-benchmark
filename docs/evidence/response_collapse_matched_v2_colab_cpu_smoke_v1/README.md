# Matched v2 Colab CPU smoke run

This archive preserves two genuine outputs from Google Colab session `run-4a9956` for one frozen matched-v2 task. The same question and response contract were used for both requests; one request included the PNG and the other supplied the question only. The answer key was kept local and is not included here.

The model returned `YES` for the image request and `NO` for the question-only request. Against the private local oracle, the image response was incorrect and the question-only response was correct (1/2 semantic and strict responses correct). This single task is an adapter smoke result only. It is not a benchmark score or evidence that image input caused the error.

## Runtime

- Model: `Qwen/Qwen3-VL-2B-Instruct`
- Revision: `89644892e4d85e24eaac8bacfd4f463576704203`
- Environment: Google Colab CPU
- Precision: FP32; PyTorch `2.14.1+cpu`
- Transformers: `4.57.1`
- Quantization: none
- Maximum new tokens: 64; greedy decoding
- Image: native 2500 × 1400; processor grid `[[1, 46, 84]]`; pixel tensor `[3864, 1536]`
- Package SHA-256: `c38eff69a647984050f91df1d4bdfe0f4be044ae849ca1a4b4a104f8241494ab`
- Source checkout recorded by the runner: `14162ac`

`raw_predictions.jsonl` contains the raw response, exact request fingerprint, termination fields, processor dimensions and per-request runtime. `requests.jsonl` is the answer-free two-request model input. `images/` contains the image supplied to Colab. `summary.json` contains only aggregate results and does not expose the answer key.

The retry used the corrected adapter that preserves raw output before parsing. The preceding parser failure is archived separately under `response_collapse_matched_v2_colab_schema_failure_v1` and is not counted as a model prediction.

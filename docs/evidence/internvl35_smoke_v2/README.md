# InternVL3.5-8B adapter smoke run

This is a completed private Kaggle smoke run, not a full evaluation. The worker returned six genuine model responses: two requests each for `image_question`, `question_only`, and `graph_question`.

- Kernel: `adityagayal/pidfactory-internvl3-5-adapter-smoke-v2`
- Model: `OpenGVLab/InternVL3_5-8B-Instruct`
- Revision: `27506812aa9914804018996329e895977ee2d0c8`
- Runtime: Transformers 4.57.1, FP16, eager attention, `device_map=auto`
- Accelerator: two Tesla T4 devices, each reporting 15,636,037,632 bytes
- Image processing: three 448×448 tiles for each 1800×1100 smoke image
- Requests: six total; every returned record has status `ok`

Raw responses, per-request processor metadata, the runtime record and aggregate smoke report are stored here. The owner-key scores use the frozen 24-item assignment denominator and count the 22 unrequested items as unanswered. Those percentages describe incomplete coverage and must not be interpreted as model accuracy. The small selected smoke subset is only adapter qualification.

A separate full development run was submitted after this smoke run. Its outputs are not included in this directory unless that run completes and is scored.

The separate full-run kernel was submitted at [PIDFactory InternVL3.5 full development V1](https://www.kaggle.com/code/adityagayal/pidfactory-internvl3-5-full-development-v1). It uses the same frozen request bundle without a per-condition limit. At evidence curation it was queued; no full-run predictions are claimed here.

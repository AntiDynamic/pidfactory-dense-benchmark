# Response-collapse diagnostic v1

A balanced 48-task exploratory set: eight independently generated graphs at each of six levels, four true and four false per level. Each task has image, directed edge-list, adjacency-list and typed-graph JSON evidence requests, crossed with Boolean JSON, plain YES/NO and randomized multiple-choice response contracts (576 requests total).

`requests.jsonl`, PNG/SVG files, `tasks.jsonl` and the manifest are answer-free. The owner key with answers, graph certificates and oracle arguments is written separately to the local `runs/` path. Never upload or commit that key. The package is frozen before model evaluation; any revisions must use a new version directory.

Every task passed semantic graph validation, registered-oracle recomputation, final SVG geometry checks, PNG artifact checks and answer balance. The renderer's current visual checks are not a general independent raster graph parser. Independent human review is pending.

Rebuild a new frozen version with `uv run python scripts/build_response_collapse_diagnostic.py --out docs/evidence/response_collapse_diagnostic_v2 --owner-key-out runs/response_collapse_diagnostic_v2_owner_key.private.json`.

## Initial actual model smoke

Qwen3-VL-2B-Instruct was run in Colab on a free CPU runtime (Transformers 4.57.1, FP32, pinned revision `89644892e4d85e24eaac8bacfd4f463576704203`). The balanced smoke used two arrow-direction tasks, one positive and one negative, under four matched evidence representations: image, directed edge list, adjacency list and typed graph JSON. It returned 8/8 semantically correct responses. The two image responses were wrapped in Markdown fences, so exact JSON-format compliance was 6/8. These two tasks demonstrate elementary direction discrimination in this run; they do not explain the earlier complex-family response collapse or estimate general performance. See `colab_cpu_balanced_smoke_qwen3vl2b_v1/` for raw responses, metadata and locally scored results.

An earlier four-request adapter smoke repeated the positive task across the same four evidence representations. It is preserved separately and excluded from the balanced result to avoid counting duplicate request contracts. Total generated responses across both runs were 12, covering 8 unique request IDs.

Colab T4 allocation was refused during the balanced run, so this smoke used CPU and must not be treated as a GPU comparison. The private repository could not be cloned from the remote runtime; the answer-free smoke package was embedded in the submitted script. The complete package remains ready for upload to an authorized Colab session. Never upload the local owner key.

For a GPU run, place the answer-free package ZIP on the Colab VM (for example, with `colab upload`) and set `PIDFACTORY_PACKAGE_ZIP` and `PIDFACTORY_PACKAGE_DIR` before executing `scripts/run_response_collapse_colab.py`. Use `colab run --gpu T4 --timeout 0` only when Colab allocates the requested free GPU. The runner does not read the private owner key.

The first multi-level Qwen3-VL-2B diagnostic completed on Colab CPU: 48 requests across 12 balanced graph tasks and four evidence representations. Semantic accuracy was 35/48 (image 9/12, edge list 9/12, adjacency list 7/12, typed graph 10/12); strict exact-format accuracy was 26/48 because all image responses used Markdown-fenced JSON. Results and failure cases are in `qwen3vl2b_colab_cpu_balanced12_v1/`. This small, clustered development sample does not explain the earlier intervention-family response pattern.

## Matched graph-representation and response-format experiment

A subsequent 72-request run evaluated the same 12 diagnostic graph tasks using three text-only representations (directed edge list, adjacency list, typed graph JSON) and two answer contracts (plain YES/NO and randomized multiple choice). It used the same pinned Qwen3-VL-2B revision on Colab CPU. There were 24 requests per representation and 36 per response format; the run contained no image requests. See `qwen3vl2b_colab_cpu_format_comparison_v1/` for raw responses, frozen answer-free requests, scoring, metadata and charts.

On this run, plain YES/NO produced 24/36 semantic-correct answers and 27/36 strictly valid responses. Randomized multiple choice produced 23/36 semantic-correct answers after conservative exact-label normalization, but only 2/36 strictly valid single-letter responses. Therefore this experiment shows marked format compliance sensitivity; it does not establish equivalent task performance across formats. Typed graph JSON was 18/24 semantically correct, directed edge list 16/24, and adjacency list 13/24 on the repeated task set. Treat these as exploratory repeated measures over 12 graph tasks, not independent sample counts or a general ranking of representations.

Responses were not globally positive in this run: among semantically parsed outputs there were 24 True and 33 False, with 15 unparsed or abstaining outputs. This differs from the historical InternVL image-condition response distribution, but does not explain it. Some long invalid outputs occurred on harder prompts under a 64-token cap; token exhaustion is possible but was not measured. The readout is exploratory, from one model configuration on CPU, and has not received independent review. An earlier version of this paragraph transposed the True and False totals; this correction is based on the preserved scored records.

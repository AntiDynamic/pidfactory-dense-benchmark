# Frozen intervention-family model inputs

This development package exports the 24 validated variants from
`generalized_dependency_families_v1` under three separate evidence conditions. Each condition has
its own shuffled request order and unrelated opaque request IDs.

| Condition | Requests | Contents |
|---|---:|---|
| `image_question` | 24 | Question, Boolean response schema, fixed generation settings, PNG file |
| `question_only` | 24 | Question, Boolean response schema, fixed generation settings |
| `graph_question` | 24 | Question, Boolean response schema, fixed generation settings, allowlisted visible graph facts |

The condition directories contain no expected answers, intervention states, family names, oracle
programs, source artifact stems or pair membership. Their `package_manifest.json` files contain
content hashes and the input contract, not the answer key. The separate owner mapping was written
to the ignored local path `runs/family_inference_inputs_v1_owner_key.json`; it is not included in
this evidence directory or Git.

Verify each package with:

```bash
uv run python -c 'from pathlib import Path; from pidfactory.family_package import verify_intervention_family_package; root=Path("docs/evidence/diagnostic_v3_2026-12-01/family_inference_inputs_v1"); [print(verify_intervention_family_package(p)) for p in sorted(root.iterdir()) if p.is_dir()]'
```

Generation command:

```bash
uv run python scripts/export_family_inference_package.py \
  --source docs/evidence/diagnostic_v3_2026-12-01/generalized_dependency_families_v1 \
  --out docs/evidence/diagnostic_v3_2026-12-01/family_inference_inputs_v1 \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --seed 1162
```

The request packages are frozen answer-free inputs. Completed exploratory model outputs and
their owner-key-scored summaries are curated under
[`docs/evidence/qwen3vl_development_v2/`](../../qwen3vl_development_v2/). The separate owner key
remains local and is never included in that evidence package.

Normalized provider outputs can be scored locally after export. Each JSONL row must contain the
opaque `request_id`, a `status` (`ok`, `abstain`, `invalid_response`, or `request_error`), and a
Boolean `answer` only when status is `ok`. Missing request IDs are retained as `not_run`.
The scorer joins these records to the private owner key and reports item accuracy, exact
dependency-pattern agreement, full-family success, variable-specific pivotal/invariant behavior,
and closest simple heuristics. It rejects duplicate or unknown IDs. Never send the owner key to a
model or cloud inference runtime.

Example local scoring command after exporting normalized predictions:

```bash
uv run python scripts/score_family_predictions.py \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --predictions runs/model_predictions/image_question.jsonl \
  --condition image_question \
  --out runs/scored/image_question.json
```

This dataset is developmental and has not received independent answerability review.

Package manifest hashes:

| Condition | SHA-256 |
|---|---|
| `image_question` | `f8a49dc18eb3f91a04ada6141aa9c241da55efe72b378c1b13b12e2c7124eb69` |
| `question_only` | `f06feb66ad86cb920d07917bde8ec676fc740d97553d2882cd2e681e26cb26db` |
| `graph_question` | `b833319a38fc8fb7bafc533e1817e699d7c9e50adae7287dbf85e13559c6254b` |

## Cloud inference handoff

The [Colab notebook](../../../../notebooks/pidfactory_qwen3vl_family_eval_colab.ipynb)
and [answer-free upload bundle](../family_eval_colab_bundle_v1.zip) are prepared. Bundle
SHA-256: `95cc8fc60d9ad5892b62003a942ada9ecf7a0e568d50d2e0cef14a47e456548e`. The bundle includes
the three verified packages and cloud runner; it excludes this README and the private owner key.

To start the run, open the notebook in Colab, choose **Runtime → Change runtime type → GPU**, run
the smoke cell, then the full-run cell. The notebook requests one actual model response per
condition for each model before the 144-request run. It saves outputs incrementally to your
Google Drive. After downloading the output archive, keep the owner key local and score each
model/condition JSONL with `scripts/score_family_predictions.py`.

## Development model results

The full 144-request development run completed in Colab on a Tesla T4. Each of Qwen3-VL-2B and
Qwen3-VL-4B received 24 requests under each of the three conditions. Model revisions, runtime
versions, raw response JSONL files, input hashes and strict owner-key scores are recorded in the
curated evidence directory. The images were 1800 × 1100 natively and processed at 1280 × 800
under the 1,048,576-pixel ceiling.

Strict assigned-task accuracies were 2B: 50% graph, 0% image and 0% question-only; 4B: 50% graph,
50% image and 0% question-only. The 2B image and question-only records all violated the strict
Boolean response contract. The 4B question-only condition abstained on every item. Both models
had zero completely correct intervention families in every condition. Semantic-normalized
scores are also reported, but do not replace the strict scores. These are exploratory results
from four small intervention families; independent blind review remains pending.

Rebuild the curated records and strict scores locally with the private owner key:

```bash
uv run python scripts/curate_qwen3vl_development_run.py \
  --run-root runs/pidfactory_colab_full_v2 \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --out docs/evidence/qwen3vl_development_v2
```

The script copies raw model outputs and writes aggregate results, but never copies the owner key.

## Kaggle execution status

Kaggle OAuth was confirmed by an authenticated read-only kernel listing. The answer-free input
package was uploaded as the private dataset
[`adityagayal/pidfactory-family-eval-inputs-v1`](https://www.kaggle.com/datasets/adityagayal/pidfactory-family-eval-inputs-v1).
A private GPU smoke kernel was created at
[`adityagayal/pidfactory-qwen3vl-family-eval-smoke-v1`](https://www.kaggle.com/code/adityagayal/pidfactory-qwen3vl-family-eval-smoke-v1).
The initial attempt failed because it assumed a fixed mounted path. Version 4 locates the
answer-free package under `/kaggle/input` and completed the smoke run. It recorded two Tesla T4
devices, loaded both pinned model revisions and produced six genuine outputs (one request per
condition and model); those outputs were accepted by the local scorer. The smoke used the Kaggle
runtime's Transformers 5.20.2 and is kept separate from the full Colab run's Transformers 4.57.1
results. Raw smoke outputs and runtime metadata are included in the curated evidence directory.
The owner key was not attached to the dataset or kernel.

The [Colab notebook](../../../../notebooks/pidfactory_qwen3vl_family_eval_colab.ipynb) remains a
fallback if Kaggle does not allocate a worker. It does not require a Hugging Face token for these
public model repositories. Never paste credentials into chat or commit them.

The model revisions were checked against the Hugging Face model APIs on 2026-12-01. Model cards
identify these repositories as public Apache-2.0 models and show their current Transformers usage:
[2B model card](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct),
[4B model card](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct), and the
[Qwen3-VL Transformers documentation](https://huggingface.co/docs/transformers/model_doc/qwen3_vl).

## Separate image-resolution sensitivity pilot

The frozen primary run retains its 1,048,576-pixel ceiling. Do not resume or overwrite primary
outputs with another image-processing configuration. The separate runner uses the same frozen
`image_question` package and can compare processor ceilings of 524,288, 1,048,576, 2,097,152,
and 4,194,304 pixels:

Run the sweep from a CUDA environment containing the current `scripts/` files and the frozen
package mounted at `<package-root>`:

```bash
python scripts/run_qwen3vl_resolution_sweep.py \
  --package-root <package-root> \
  --out /kaggle/working/qwen3vl_resolution_sensitivity_v1 \
  --model 2b \
  --limit 8
```

This initial low-resource pilot uses the first eight requests in the already shuffled, frozen
request order. After inspecting memory, latency, and actual processed dimensions, a complete
same-package sweep can be run to a fresh output directory by omitting `--limit`.

The experiment writes a separate JSONL and metadata record for each ceiling. Each response
records native PNG dimensions, processor grid dimensions/cells, an estimated visual-token count
when the processor exposes its merge size, estimated processed dimensions and area ratio, GPU
peak allocation, and latency. The owner-side analyzer joins the private key with source SVG text
metrics locally, without writing answer, state, tag, or source-stem values into its report:

```bash
uv run python scripts/analyze_qwen3vl_resolution_sweep.py \
  --package-root docs/evidence/diagnostic_v3_2026-12-01/family_inference_inputs_v1 \
  --output-root runs/qwen3vl_resolution_sensitivity_v1 \
  --owner-key runs/family_inference_inputs_v1_owner_key.json \
  --source-diagrams docs/evidence/diagnostic_v3_2026-12-01/generalized_dependency_families_v1/diagrams \
  --model 2b \
  --out runs/qwen3vl_resolution_sensitivity_v1/2b_owner_resolution_report.json
```

The label metric is nominal SVG font em height projected through the observed resize, not an
ink-mask glyph bounding box. Processor ceilings are not guaranteed output dimensions: use the
actual grid and size fields when analyzing results. The current PNGs are 1800×1100 (1.98 MP), so
a 4 MP ceiling cannot add source detail and is included only to confirm native-resolution
behavior. Manual inspection of the rendered text after preprocessing remains a separate review.

This is a development-only, nonreplicated family pilot. It changes image preprocessing and must
not be pooled with the frozen primary condition or treated as a clean estimate of diagram
complexity effects.

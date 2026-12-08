# M19.3 — Controlled visual reasoning and shortcut analysis

## Protocol status

The matched input-condition contract is implemented. The frozen selection is
[`docs/evidence/m19_3/frozen_inputs.json`](evidence/m19_3/frozen_inputs.json),
SHA-256 `d99ffff3a69497c008cbaf3522ada7270ae80f575eaa84e6bea041c6724cd71f`.
It was created before any M19.3 model responses. The source is the validated
`runs/m14_main42` run; its manifest hash and every selected source PNG hash are
recorded in the freeze.

The selection contains six main items and the one member needed to complete
`pair-layout-005`: direct connection (one true and one false), count, tag,
instrument association, and control tracing. It is a small diagnostic sample,
not a representative estimate of model performance. The pair variant repeats
the tag question over a layout-invariant image.

The conditions share prompt version `m19_matched_v1`, response schema,
generation settings, model and question text:

- `image_question`: validated source PNG plus question.
- `question_only`: question and schema only; the payload has no image field,
  empty image, task identifier, graph, or answer key.
- `graph_question`: implemented as an optional exploratory condition. It
  serializes allowlisted component tags/types/port roles, junction tags/kinds,
  and typed connections. It excludes graph/pattern IDs, metadata, assumptions,
  oracle and answers. It is not part of the primary benchmark.

The model-facing prompt says to use evidence included in the request and to
abstain when insufficient; it does not instruct the no-image condition to
abstain. Frozen manifests record condition, prompt, schema, image or graph
evidence hashes, settings, and model identity, so resume rejects cross-condition
or changed-input artifacts.

## Question and answer-prior audit

The source run has 18 tasks, two per family. Its observed answer classes are:

| Family | Observed answers | Interpretation |
| --- | --- | --- |
| Bypass | true: 2 | Strong sample prior; too few items to infer general leakage |
| Branch | 1: 1, 2: 1 | Balanced in this sample |
| Count | 1: 2 | Strong sample prior |
| Control | two distinct PIC tags | Instrument-class knowledge can narrow the prefix, not determine the full tag |
| Crossing | true: 2 | Strong sample prior and a wording defect in the old template |
| Direct | true: 1, false: 1 | Balanced in this sample |
| Instrument | two distinct PT tags | Instrument-class knowledge can narrow the prefix, not determine the full tag |
| Path | true: 2 | Strong sample prior |
| Tag | XV: 1, CV: 1 | Prefix class varies; exact suffix still requires reading evidence |

Across Boolean items, 7/8 answers are true. This is a descriptive prior over a
tiny generated run, not a fitted baseline or an estimate for the complete
factory. The crossing question in this saved historical run says “filled-dot
junction” while asking whether the lines are joined. That wording gives away
the marker state. New tasks now use the neutral template “Do the process lines
connect at marker …?” and record question-template version
`m19_3_neutral_crossing_v2`. Existing M14 artifacts are immutable historical
evidence and were not rewritten.

The deterministic shortcut screen now detects this semantic cue. Running it
over the existing 18 main tasks and 7 pair variants produced exactly two
`question_states_marker_semantics` findings, corresponding to the two historical
crossing questions. This audit used the saved answer key locally; it did not
send any privileged data to a model.

The six frozen main tasks do not include the crossing template. Their direct
connection questions include both Boolean outcomes. Count, upstream-tag,
instrument and controller questions permit category priors (for example, a
pressure transmitter tag commonly begins `PT`); those priors do not specify
the exact tag. No held-out fitted heuristic is claimed here. The selected
sample must not be used to train a tag-prefix or family-majority baseline.

## Model result

Not yet measured in this working session. No M19.3 GPU response or accuracy is
claimed. The runtime preflight currently reports approximately 3 GiB free
physical memory, below the established 6 GiB start threshold for the 4B
Vulkan profile. The experiment is deferred until that guard is met; the
selection and output directories remain ready. This avoids treating a model
startup under memory pressure as a valid comparison.

When run, preserve separate outputs for each condition under
`runs/m19_3_image_question` and `runs/m19_3_question_only`. Report all raw
responses, explicit state counts, latency, tokens, pair consistency and
condition-specific input hashes. The earlier M19.2 answers used different
runtime settings and are not to be pooled with this experiment.

## Reproduction

Run the local launcher twice with the frozen selection and same runtime
settings. Use `--input-condition image_question` with
`--prompt-version m19_matched_v1`, then repeat in a fresh output directory
with `--input-condition question_only`. The six main task IDs and pair ID are
listed in the freeze. Keep the established balanced profile: Vulkan0, 99 GPU
layers, context 2048, batch 512, microbatch 128, MTMD batch 256, image minimum
1024, Flash Attention auto, one slot, and at most three requests per server.
For the 4B run require at least 6 GiB available memory at startup and stop if
runtime availability drops below 1.5 GiB.

## Implementation and verification

The local request now has a typed `InputCondition`; payload assembly adds a PNG
only for `image_question`. The graph diagnostic uses an explicit allowlist.
Input condition, prompt version and condition-specific input hashes enter the
frozen resume identity. The CLI and local PowerShell launcher expose the
condition. The new crossing wording is versioned on generated task provenance.

Focused verification to date: `uv run pytest -q
tests/unit/test_local_vlm.py tests/unit/test_oracle_evaluate.py
tests/unit/test_shortcuts_and_preflight.py` — 38 passed in 2.79 seconds.
Ruff checks and format checks passed; `uv run mypy src` passed across 40 source files. The full test
suite and live M19.3 inference have not been run in this milestone.

# Cross-run targeted model diagnostic summary

This is a sanitized, aggregate summary of two existing inference reports. No new model requests were made for this analysis. It is a small, targeted stress-test record, not a representative accuracy estimate or a replacement for the frozen primary benchmark.

## Results, kept by run and model version

| Run | Model as reported | Main questions | Correct | Related mirror states | Correct across original + mirror states |
| --- | --- | ---: | ---: | ---: | ---: |
| Earlier hard set | GPT-5.5 (`gpt-5.5-2026-04-23`) | 20 | 18 (90%) | Included in 20 | — |
| Earlier hard set | Gemini 3.1 Flash-Lite | 20 | 12 (60%) | Included in 20 | — |
| New three-question run | GPT-5.5 (alias; snapshot not recorded) | 3 | 3 (100%) | 3 | 5/6 total states |
| New three-question run | Gemini 3.8 Flash | 3 | 2 (66.7%) | 3 | 4/6 total states |

The nominal main-question total for the two GPT-5.5 reports is 21/23. This is not presented as one benchmark score: the second report does not record the pinned GPT snapshot or complete request fingerprint, and its image files were unavailable for cross-run hash comparison. Gemini 3.1 Flash-Lite and Gemini 3.8 Flash are different model versions and are not pooled.

![Accuracy by run and reported model](charts/scores_by_run.png)

## Matched layout observations in the new report

The three questions were each shown in an original and mirrored layout. Per-model results from those six related image presentations:

| Question type | GPT-5.5 | Gemini 3.8 Flash |
| --- | ---: | ---: |
| Crossing interpretation | 2/2 | 2/2 |
| Directed route existence | 2/2 | 0/2 |
| Shortest-route segment counting | 1/2 | 2/2 |

![Per-model accuracy on original and mirrored states](charts/paired_layout_results.png)

The overall row-level pair table in the source report is not model-specific. It marks every pair as answer-preserving even though the model-level outputs show that GPT-5.5 changed its route-count answer on one mirror pair. Per-model scores above are therefore the appropriate reading; the aggregate pair relation score should not be interpreted as both models being invariant.

## Behavioral interpretation

- **Direction-sensitive reachability is a useful discriminator in these examples.** GPT-5.5 answered the new positive reachability question correctly on both layouts. Gemini 3.8 Flash gave the same incorrect negative answer on both. The stable error suggests that this mirror transformation did not cause the miss; the report does not establish whether the underlying issue was arrow reading, connectivity tracing, or question interpretation.
- **Route-segment counting may be layout-sensitive for GPT-5.5.** It was correct on the original and wrong on the mirrored rendering, while Gemini 3.8 Flash was correct on both. A separate earlier GPT-5.5 count item was also wrong. This is a repeated error category worth probing, but it does not reveal the model's internal reasoning.
- **The crossing example did not separate the models.** Both models answered it correctly on both layouts. One small pair is not evidence that crossing interpretation is broadly solved.
- **Gemini direction errors differed between versions.** In the earlier run, Gemini 3.1 Flash-Lite tended to return positive answers on selected negative direction states; in the new run, Gemini 3.8 Flash returned negative answers on a positive route-existence case. These are different models and tasks, so this points to a test category for follow-up, not a shared model-family mechanism.

The inference reports contain final outputs, not private reasoning traces. The descriptions above are behavioral hypotheses from answer patterns only.

## New-run generation context and limits

The downloaded report records 13 generation attempts, 3 accepted images, and 10 rejected candidates (9 layout-infeasible, 1 visual-quality rejection), for a 23.1% observed acceptance rate. It reports 3 graph/topology instances, 2 question families, zero instrument steps and zero relevant branches. The questions probe crossings and process routes; this run does not demonstrate dense instrumentation reasoning or calibrated visual difficulty.

The HTML reports Gemini cost as zero under a `FREE_TIER_ASSUMED` label. The assumption is not an independently verified billing record. Its GPT cost is reported as $0.1299. These cost fields are not combined with the earlier run's standard-price-equivalent estimates.

## Evidence and provenance

- Earlier run report: `runs/gpt55_gem31_hardset_20261206/expanded20/report.md` (local, ignored run artifacts); source commit recorded there as `6c4520e6b0f95c579cfc28b33d2383890ff6a4f2`.
- New run source: a downloaded HTML result report supplied for analysis. It reports Python 3.13.17 on Windows 11, but does not include the source commit, pinned GPT model snapshot, exact request hashes, or raw provider response archive.
- The HTML references sibling `diagrams/` and `pairs/` images that were not included in the downloaded copy. Consequently, the new run's image pixels, visual artifacts, and cross-run duplicate status were not independently checked here.
- The HTML labels its rows as real provider inference; this aggregate record treats those as reported results and does not claim independent provider-side authentication.
- The full detailed analysis, including task-level answer details, stays in the ignored local `runs/` directory. This tracked summary intentionally excludes task IDs, exact reference answers, owner mappings, credentials, and raw model responses.

## Verification record

Documentation and figures were generated from the two saved result summaries; no model inference, dataset generation, or software tests were run for this documentation-only selection. New run statistics and output counts are transcribed from the supplied report. The charts are derived from the per-model counts above.

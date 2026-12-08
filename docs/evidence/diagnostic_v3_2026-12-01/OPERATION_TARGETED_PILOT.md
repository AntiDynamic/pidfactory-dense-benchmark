# Operation-targeted development pilot

Date: 2026-12-01. This is a small development run, not the final benchmark and not independent review.

## Reproduction

```bash
uv run pidfactory generate --config examples/diagnostic_v3.yaml --out runs/diagnostic_pilot_primary_routed_20261201
uv run pidfactory validate --run runs/diagnostic_pilot_primary_routed_20261201
```

Manifest SHA-256: `9495e3f45da85892c7de66337f8bd275c8b2a5e9a0ec5d9f7b79b49c8d315880`.

Saved-byte result: `VALIDATION PASS — 12 tasks, 6 pair variants checked`.

## Generation and saved-task measurements

- 12 accepted main tasks in 17 candidate attempts; 5 rejected candidates.
- Rejection records classify all 5 as `layout_infeasible`; their detail strings comprise 3 no-applicable-question cases and 2 geometry failures (one `false_junction`, one `canvas_clipping`). No validation criteria were weakened.
- 6 structural patterns, 5 question families, 10 typed topology classes among 12 main tasks (one class has two members), and 12 unique graph identities.
- 6 scored pair variants: 5 answer-preserving layout pairs and 1 answer-changing topology counterfactual (true → false). Pair members were separately validated by the saved-run validator.
- Oracle programs actually emitted: `marker_has_junction`, `reachable_process`, `shortest_process_route_length`, `exists_path_avoiding`, `compare_branch_route_lengths`, and `outgoing_process_degree`.
- Requested capabilities appear as the primary capability on the accepted main task. The multi-hop request emitted shortest-route-length programs; compositional requests emitted branch route comparisons; counterfactual request emitted a bypass question with a topology pair; layout-invariance request emitted an actual layout pair.
- Main-task Boolean answers: crossing 1 true / 1 false; branch 1 / 1; bypass 2 / 1; path 1 / 0. The counterfactual pair adds an opposite-answer bypass member, so scored bypass instances including that variant are 2 / 2. This is not globally answer-balanced: direct connectivity has no accepted task in this pilot, and several operation/answer strata have only one example.
- Longest process path depth histogram: 2:1, 4:4, 6:3, 8:4. This describes the generated graph, not the path required by every question.
- Tag screen: 91 tags; 83 have numeric suffixes; no complete arithmetic sequence detected. This heuristic does not prove shortcut resistance.
- `uv run pidfactory screen-shortcuts --run ...` screened all 18 scored tasks; it reported no findings. Per-family majority fractions were branch 0.40, bypass 0.50, crossing 0.50 and path 0.40. This image-independent heuristic is not proof that images are necessary or that all shortcuts are absent; its output is retained as `shortcuts.json` in the ignored run.

The generation code still starts from a selected grammar motif and uses bounded rewrites plus validation. Program allowlists now enforce operation-level capability routing, but there is not yet a general constructive graph contract or independently controlled visual/structural/logical difficulty ladder.

## Example records

- Crossing negative: “Are the two process lines connected at marker X-3702?” → false (`marker_has_junction`).
- Crossing positive: “Are the two process lines connected at marker J-2127?” → true (`marker_has_junction`).
- Multi-hop: “On the shortest depicted process-piping route following the arrows, how many pipe segments connect IN-2873 to OUT-2878? Give an integer.” → 6 (`shortest_process_route_length`).
- Constrained reachability: `exists_path_avoiding` generated true and false main examples; the CF pair also changes true to false under its recorded graph edit.
- Compositional comparison: `compare_branch_route_lengths` generated both Boolean outcomes.

Question wording above is taken from saved task records. Correctness is established by the executable oracle and saved-byte validation, not by independent human signoff.

## Visual inspection and review gate

Native-resolution 1600 × 1000 images inspected internally: one unconnected crossing, one filled-dot junction, and a six-segment serial route. The crossing marker and line legend were visible; the serial labels and arrows were distinct at this output resolution. This is an internal visual check. No human, independent image-capable AI, or qualified domain review has occurred. A neutral blind-review export and private mapping are generated separately under the ignored run directory; review responses remain pending.

Blind export command:

```bash
uv run pidfactory blind-review-export --run runs/diagnostic_pilot_primary_routed_20261201 --out runs/diagnostic_pilot_primary_routed_20261201_blind_review --mapping runs/diagnostic_pilot_primary_routed_20261201/audit/private_mapping.json --seed 20261201
```

It exported 18 neutral question/image records (12 main tasks plus 6 pair variants). The package has no answer, oracle, graph, capability, pair, or pattern fields in its questions CSV. The owner mapping stays outside the review package under the ignored source run; it must not be sent to reviewers.

## Limits

This pilot does not demonstrate all 15 taxonomy items, exact per-operation answer quotas, visual-difficulty control, general compositional programs, fully matched intervention pairs, human answerability, engineering-standard compliance, or model performance. It is development evidence only. Historical M14/M19 artifacts and results remain separate.

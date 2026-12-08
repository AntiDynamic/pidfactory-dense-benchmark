# diagnostic_v3 capability coverage audit

Audited against current source on 2026-12-01. Status reflects the complete task contract, not merely the existence of a label or an oracle. No capability currently meets the project's strict “fully implemented” bar of controlled structures, difficulty, positive/negative cases, evidence, appropriate pairs, independent verification and regressions.

| Capability | Status | Current structures / operations | Positive and negative | Difficulty / evidence / pairs | Main gap |
|---|---|---|---|---|---|
| Symbol recognition | Partial | COUNT, `count_components` | Count values vary; no controlled presence/absence | Generic structural difficulty; component evidence boxes | No targeted symbol confusability or matched controls |
| Text recognition | Partial | TAG, `tag_of_process_predecessor` | Tags read from supported predecessor relation | Component evidence region; no calibrated visual difficulty | No isolated OCR controls or tag-size ladder |
| Text-symbol binding | Partial | TAG/INSTRUMENT/CONTROL operations | Multiple operation outcomes, not distractor-controlled | Entity evidence boxes; no controlled pair suite | Association distractors and binding intervention absent |
| Line-type discrimination | Partial | `measurement_target`, `control_signal_source`; process-only path oracles | Some typed-edge distinctions, no balanced diagnostic set | Some edge IDs in oracle evidence; no edge-level image annotations | Dedicated matched same-geometry edge-type probes absent |
| Crossing and junction discrimination | Partial | CROSSING, `marker_has_junction`; CROSSING and SPLIT_MERGE structures | True and false are constructible; balanced crossing pair in `diagnostic_pilot_crossing_fix_20261201` | Marker region; no broad matched crossing ladder | Only a small pilot; no independent review or generic counterfactual pair contract |
| Direct connectivity | Partial | DIRECT, `direct_process_connection` | Generator deliberately targets Boolean class where feasible | Component boxes and selected edge IDs | Negative cases not structurally matched; visual proximity intervention absent |
| Directional reasoning | Partial | PATH/TAG, reachability and predecessor oracles | Both reachability classes where graph supports them | Existing hop proxy is generic; no matched direction-reversal suite | Arrow-specific reasoning-depth control absent |
| Multi-hop connectivity | Partial | PATH, `shortest_process_route_length` | Requires a valid directed route; no matched false route-length operation | Route length recorded as hops; component/edge IDs, but no route geometry evidence | No constructive 2/4/6/8 ladder; actual segment semantics need more validation |
| Branch reasoning | Partial | BRANCH/BYPASS, outgoing degree, branch route comparison, avoid-path | Mixed outcomes supported; generation not strict quota by structure | Branch length proxy; edge/node IDs | Nested depth, all-route semantics and branch-controlled pairs absent |
| Constrained reachability | Partial | BYPASS, `exists_path_avoiding` | Both answer classes selectable from available candidate nodes | Generic hop proxy, component IDs; no all-route visual evidence | No constructive required-plus-avoid constraints or route-depth control |
| Instrument/control tracing | Partial | INSTRUMENT/CONTROL, measurement target and control source | Actual graph relationships answerable; not adversarially balanced | Some component/edge evidence; two-step proxy for control | Independent chain/distractor construction and line-type pair controls absent |
| Compositional logic | Partial | BRANCH `compare_branch_route_lengths` | Boolean target can be selected if unequal routes exist | Route nodes/edges; generic route length | Single comparison only; no general composition or constraint ladder |
| Counterfactual reasoning | Partial | BYPASS base question plus topology-counterfactual pair transform | Opposite answers are generated when transform feasible | Pair records/change IDs; underlying oracle recomputes | Limited to current bypass transformation; no general immutable graph edit suite |
| Layout invariance | Partial (pair-only) | Layout variants using same semantic graph | Answer preserved by construction and validated | Pair metadata and same graph hash | Small set; no matched multi-orientation contract or image review |
| Distractor resistance | Unsupported | No distractor-specific generator contract or oracle operation | Not deliberately controlled | No distractor features/pairs | Capability is documented/routable in taxonomy but must not be presented as generated coverage |

## Existing implementation evidence

- Capability catalog and pattern/program maps: `src/pidfactory/capabilities.py`.
- Requested-capability pattern selection, program allowlists and bounded candidate validation: `src/pidfactory/tasks.py` and `src/pidfactory/oracle.py`.
- Question oracle, route enumerators, answer schemas and evidence IDs: `src/pidfactory/oracle.py`.
- Task capability labels, generic difficulty/evidence fields, pair metadata: `src/pidfactory/task_schema.py`.
- Layout and topology pair mechanisms: `src/pidfactory/pairs.py`.
- Graph diversity summaries: `src/pidfactory/diversity.py`.
- Specific operation/crossing regressions: `tests/unit/test_capabilities.py`, `tests/unit/test_expanded_grammar.py`, `tests/negative/test_oracle_registry.py`.

The pilot's label catalog exceeds demonstrated coverage. Operation-level allowlists now prevent several family-to-capability mismatches, but requested structures are still selected from motifs and rejected if unsuitable. Capability targeting is therefore partial and not yet a typed constructive graph-generation contract.

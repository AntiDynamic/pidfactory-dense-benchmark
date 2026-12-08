# Testing, verification and release gates

The goal is reliable evidence without wasting hours on redundant generation. Read [TESTING_STRATEGY](../TESTING_STRATEGY.md), [VALIDATION](../../VALIDATION.md), [CLI_AND_ACCEPTANCE](../../CLI_AND_ACCEPTANCE.md) and the current tests/CI. The owner paused coding at M19.3; do not run these gates automatically for a docs-only handoff.

## Routine test selection

```sh
uv sync --locked --dev
uv run ruff check .
uv run ruff format --check .
uv run mypy src
# When relevant, one fast tier:
uv run pytest -q -m "not integration and not slow and not research"
# Minimal CLI integration when affected:
uv run pytest -q tests/integration/test_cli.py::test_demo_is_offline_and_complete
```

Run targeted tests first for each changed contract. Fast tier, static checks and integration are suitable for a feature checkpoint, not a mandatory repeat after every edit. Docs-only changes: check diff, links, filenames, commands against help/source, Markdown and factual consistency. No full suite or model inference just for documentation. Full suite is a release checkpoint or explicit high-risk request. Never mark a slow test just to hide failures; keep meaningful negative assertions and independent copies of fixture data. Session cache avoids duplicate generation; don't share mutable task dicts or corrupt canonical fixtures. Capture command, revision, exit status, durations and failures; interrupted means interrupted.

| Change area | Target tests/experiments |
| --- | --- |
| Config/canonicalization | tests/unit/test_canonical_config.py; reject unsafe YAML/unknown profiles and preserve legacy defaults |
| Graph/grammar/rewrites | tests/unit/test_domain_graph.py, test_expanded_grammar.py, test_rewrites.py; tests/negative/test_rewrite_negative.py, test_negative_fixtures.py |
| Quotas/diversity | tests/unit/test_family_quota.py, test_topology_isomorphism.py; tests/test_diversity.py; small graph-only experiment |
| Layout/render | tests/unit/test_layout.py, test_framing.py, test_render_profile.py, test_validation_layers.py; tests/negative/test_visible_terminals.py, test_raster_collisions.py, test_visual_quality_mutations.py, test_layout_pair_crossings.py; a few actual native PNGs |
| Oracle/scoring | tests/unit/test_oracle_evaluate.py; tests/negative/test_oracle_registry.py; independently checked path/order/count/branch answers |
| Saved bytes | tests/negative/test_run_verifier.py; tamper graph, SVG, PNG, task/key, manifest/quotas/rewrite history and verify failure |
| Pairs/report | tests/unit/test_pair_scoring.py, test_report.py, test_reviewpack.py; both-correct plus relation, unscorable and abstain handling |
| Model/provider/shortcuts | tests/unit/test_local_vlm.py, test_shortcuts_and_preflight.py, test_oracle_evaluate.py; fake transport, no answer leakage, timeout, resume, condition isolation |
| Determinism | tests/property/test_determinism_and_metamorphics.py; same seed/config, different seed, typed isomorphism, layout invariant/counterfactual |
| CLI/package | tests/integration/test_cli.py, doctor/help, minimal offline demo, saved validation, uv build |
| OS-specific runner | New isolated tests for quoting, spaces/Unicode paths, owned process cleanup, memory guard, telemetry missing fields, timeout/resume; actual platform smoke after permission |

Test filenames in the table without a leading directory inherit the preceding directory on that row. Inspect current test names/markers before targeting. Runtime experiments are not part of routine pytest or CI; no real model calls during unit/integration tests.

## Extensive final release matrix (planned, not passed)

Perform once at candidate SHA on a clean checkout/worktree with locked dependencies; use unique ignored run dirs. Schedule expensive checks explicitly with owner, disk/RAM budgets and time caps. CI may be preferable for full CPU tests; do not assume a GPU runner or default-branch dispatch availability. Do not repeatedly rerun all tests to fix one failure.

| Gate | Evidence required |
| --- | --- |
| R1 Clean environment | Git SHA, OS, Python 3.13, uv lock, graphics stack/font versions; locked sync, CLI help, doctor, static checks, build and install wheel/sdist in fresh env. |
| R2 Full tests | `uv run pytest -q --durations=30`; capture full stdout/stderr, duration, exit status, collection counts, skipped/failed reasons. Historical 157/157 owner report not sufficient. |
| R3 Offline workflow | `uv run pidfactory self-test`; `uv run pidfactory demo --offline --seed 42 --out runs/release-demo-001`; independent validate of saved bytes; mock label correct; report renders. No outbound inference/network during commands. |
| R4 Deterministic replay | Same seed/config/commit/renderer stack in two unique dirs, compare canonical graph/task/answer/render hashes, exclusions documented; additional seed; different platform raster variability disclosed. |
| R5 Invalid artifact rejection | Meaningful mutations for wrong/dangling/role-incompatible port, fake junction, obscured tag, terminal gap, route crossing, bad key, corrupted image, stale hashes, invalid rewrite history, incorrect quota and pair declaration. Every expected fatal code rejected. |
| R6 Visual and semantic coverage | Native PNG review per supported motif/profile, all question families and representative dense/complex layouts; connected terminals, legible tags, symbol legend, direction, actual measurement/control edges, no misleading overlaps; six-layer checks; exact question evidence. No OCR-only signoff. |
| R7 Diversity and balance | Graph-only class membership; accepted rendered tasks separately; all intended family quotas, answer-class distributions, rejection histogram, typed topology overlap across frozen splits, tag/layout diversity, structural proxy limits. |
| R8 Pair and leakage | Full variant validation; layout pairs preserve answers and topology, counterfactual changes only intended semantics and expected answer; neutral questions, no answer-bearing metadata; shortcut screen + matched no-image control. |
| R9 Blind/domain review | Answer-first independent review with frozen predictions; discrepancy report; human/domain expert signoff separately. Do not claim certification. |
| R10 Real model evaluation | Frozen exact inputs/model/runtime, isolated provider, request/state/coverage/accuracy/pair metrics, raw evidence and retry history; resource logs; no unauthorized cloud spend; labeled small sample limits. |
| R11 Cross-platform | At least original Windows and a verified Linux clean install/offline smoke if available; Fedora/Arch separately labeled, no claim based solely on Ubuntu CI. Additive runner tests on target OS and platform-aware graphics results. |
| R12 Security and licensing | Review git diff/tree, dependencies and notices, secrets and private mapping exposure, safe paths/subprocess/loopback, official licensing, proprietary status and owner permission before public release. |
| R13 Release/report | Exact candidate SHA, workflow run IDs/status, dataset manifest hashes, model settings, reproduction steps, report/gallery, failures, outstanding claims and owner review/approval. |

## Release workflow commands

Existing [.github/workflows/ci.yml](../../.github/workflows/ci.yml) runs on PRs and pushes to main; the manual [release verification workflow](../../.github/workflows/release-verification.yml) has 120-minute limit. Neither a branch push nor an exit-0 wrapper is proof all tasks passed. For manual dispatch verify workflow exists on default branch and supports the target ref; if unavailable, run equivalent approved commands locally or CI separately. Preserve output. Do not change triggers or branch protections to fabricate status.

```sh
uv sync --locked --dev
uv run ruff format --check .
uv run ruff check .
uv run mypy src
uv run pytest -q --durations=30
uv run pidfactory doctor
uv run pidfactory self-test
uv run pidfactory demo --offline --seed 42 --out runs/release-demo-001
uv run pidfactory validate --run runs/release-demo-001
uv build
```

For graph exploration, use `scripts/grammar_diversity_experiment.py --help` then a small bounded count and fresh output in runs/. Render a tiny representative set before larger generation. `scripts/multiseed_evidence.py` and `render_expanded_examples.py` may write tracked evidence if run with defaults; inspect source first and use scratch copies/fresh output. Before expanding to 36/90/180 tasks verify acceptance rate, memory/time budget and research need. Larger counts are proposals, not routine tests. Record actual dataset cardinality, classes, rejections and any stop, never inflate generated graphs into valid image tasks.

## Failure protocol

Stop on failed preflight, missing source hashes, unsafe memory, device loss, corruption, unexpected network or answer leakage. Preserve failing artifacts and original test evidence. Isolate one reproducer, fix only the affected contract with permission, rerun targeted checks, then relevant wider gate. No timeout inflation, skipping assertions, secret exposure, data rewrites, or automatic infinite retries. Report all deferred gates. Final acceptance requires explicit owner review of evidence and unresolved scope.

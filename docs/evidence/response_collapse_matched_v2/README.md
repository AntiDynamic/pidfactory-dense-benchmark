# Matched counterfactual diagnostic v2

This exploratory package contains 16 graph-certified pairs (32 image variants), each evaluated under image-question and question-only conditions (64 requests). Within each pair, the question, visible tags, component identities, equipment and graph layout are fixed. Exactly one declared process connection is direction-reversed; the rendered arrow evidence and exact directed-reachability answer change. Positive and negative answers are balanced within every pair. The question text and response instruction are identical across both variants and both evidence conditions.

The four graph-construction templates are distinct monotone series/parallel dependency expressions. Four seeded graph instances are constructed per template. This is a controlled intervention pilot, not a broad topology benchmark or independent PNG parser.

`requests.jsonl`, `tasks.jsonl`, PNGs and SVGs contain no expected answers, hidden state, family mapping, or oracle arguments. The local owner key is written to the `runs/` directory and must not be uploaded. `pair_visual_audit.json` records pair membership and visual-difference measurements but omits the answers and intervention-state bits. `shortcut_audit.json` records matched features and baseline logic, and leaves learned held-out classifiers explicitly unmeasured.

The exact question text occurs twice per pair with opposite answers, so any deterministic question-only rule has 50% pair accuracy. This removes within-pair cues from question wording, tag identity, equipment roles, constraint count, question length and template wording; it does not prove that all possible visual shortcuts are absent.

Every graph is checked by the semantic graph validator and exact route oracle; every rendered state passes the current saved SVG/PNG artifact checks. The paired images are then compared pixel-by-pixel, and pairs with broad changes are rejected. This is not general PNG-to-graph reconstruction. Human review is pending.

Build a new frozen package and local answer key with:

```bash
uv run python scripts/build_response_collapse_matched_v2.py \
  --out docs/evidence/response_collapse_matched_v2 \
  --owner-key-out runs/response_collapse_matched_v2_owner_key.private.json
```

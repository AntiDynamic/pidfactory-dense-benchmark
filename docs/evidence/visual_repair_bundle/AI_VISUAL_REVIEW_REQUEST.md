# AI / human visual review request — refreshed M10–M14 output

## Status (do not alter without an actual reviewer)

- `AI_VISUAL_REVIEW: COMPLETED_WITH_BLOCKERS` — this refers to the **original** 20-image review of `abe100e`; it is not approval of the refreshed output.
- `VISUAL_AUTOMATED: PENDING_FINAL_GATES` — the owner requested immediate push; the full pytest and remaining CLI gate sequence were stopped and are not reported as passed.
- `HUMAN_SIGNOFF: PENDING`
- `DOMAIN_EXPERT_SIGNOFF: PENDING`
- `LIVE_VLM_EVALUATION: NOT_STARTED`

This request is for the owner's later visual review. It does not claim that a human, domain expert, image-capable autonomous agent, or multimodal model has approved the refreshed images.

## What changed

The original review (`source_review/PIDFACTORY_VISUAL_REVIEW_20_IMAGES.md`) found detached inlet terminal bars, text/route collisions at delivered PNG resolution, crowded dense layouts, excessive whitespace, weak pair provenance, and no exact image-to-question/answer review surface.

The refreshed source adds or repairs:

1. Visible terminal attachment derived from each terminal's declared process-side port, with saved-SVG gates for missing, detached, or extra terminal strokes.
2. Deterministic real-font width metrics, tighter owner-only label/route contact rules, crossing avoidance, final-resolution raster text/route collision auditing, and `layout_infeasible` rejection with typed reasons.
3. Dynamic content-aware `viewBox` framing shared by base/counterfactual pair members.
4. Nonsequential visible tag numbers plus explicit tag-regularity and structural-distribution reporting.
5. Exact pair provenance: image refs, SVG/PNG hashes, viewBoxes, and exact removed/added edges and nodes.
6. Audit-only question gallery, overlays, `audit_questions.json`, `audit_questions.csv`, pair cards, and this review bundle.

The legend defines double bars as a **project-defined off-page process boundary**. This is not a claim of ISO, ISA, PIP, or DEXPI conformity. The drawings are synthetic benchmarks, not engineering designs.

## What to inspect

1. Start with `contact_sheets/all_25_refreshed_images.png`, then `contact_sheets/all_18_model_facing_main_images.png` at full image resolution where possible.
2. Inspect the eight `side_by_side/*.png` sheets. These compare an original reviewed image with a **representative refreshed image of the same defect class**. Different graph IDs mean these are not seed replays.
3. Inspect `pair_cards/*.png` for all seven scored pair variants. Each card shows the base and variant images, exact reference answers, graph-diff counts, hashes, and shared viewBoxes. The full edge-level diff is in `audit_questions.json` and `EVIDENCE_MANIFEST.json`.
4. Use `EXACT_QUESTIONS_AND_ANSWERS.md`, `audit_questions.json`, or `audit_questions.csv` to read the exact question and reference answer for every image. Question text and answer keys are review-only and never embedded in the model-facing PNGs.
5. Use `review_pack/overlays/` for evidence-region boxes. These overlays are audit-only and must never be used as model input.

## Review questions

For each refreshed image, decide:

- Do visible inlet/outlet bars meet the process line without an unexplained gap?
- Does any long tag or label overlap an unrelated pipe, valve, junction, crossing marker, or signal line?
- Is the open crossing marker visibly distinct from a filled junction, and is its project-defined convention stated in the legend?
- Is the relevant tag or symbol for the exact question actually visible and unambiguous?
- Does the model-facing image contain no question text, answer, oracle program, or audit highlight?
- For each pair, is the intended visual change the only conspicuous semantic change, and do the stored answers/diffs agree with what is pictured?

Record any disagreement with the reference answer explicitly. Do not treat this automated bundle as proof that the answer key is correct.

## Blind review status

A sampled image-only package is provided in `blind_review/questions_only.json` and `questions_only.csv`. It intentionally omits reference answers. It covers both answer polarities where available for each of the nine question families and all pair variants.

The current agent and a separate subagent both received `this model does not support image input` when attempting to read PNGs. Therefore no blind answer set was fabricated and no disagreement rate is claimed. A human or image-capable reviewer can complete this step from the blind package; record answers separately before opening `EXACT_QUESTIONS_AND_ANSWERS.md`.

## Comparison with the original review

The original review's sampled images were all assessed as blocked or conditional. The refreshed automated evidence reports zero fatal saved-SVG visual-quality violations across 25 images, zero final-resolution text/route ink hits in the sampled probes, and zero saved-terminal gaps. These are machine checks, not human approval. The owner must decide whether the perceptual defects are actually gone.

No new standards conformance, process-safety, VLM-difficulty, human-review, or real-model evaluation claim is made.

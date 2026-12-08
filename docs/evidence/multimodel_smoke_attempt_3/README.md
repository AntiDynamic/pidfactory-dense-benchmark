# Multi-architecture development run 3

This private Kaggle worker ran on two Tesla T4 GPUs with Transformers 4.57.1, PyTorch 2.11.0+cu130, and Python 3.13.16. It completed all 72 frozen requests for SmolVLM2 2.2B (24 image, 24 question-only, 24 graph) at revision `be92141c8d0ceb98596a923c308ac2bbb4a7c466`. Image inputs were 1800 × 1100 and produced 13 × 384 × 384 image tiles. Raw responses, processor metadata, model settings and runtime summaries are preserved.

## SmolVLM2 results

Under the frozen strict JSON Boolean contract:

- Image + question: 0/24 correct; all 24 outputs were invalid plain `yes`/`no` responses.
- Question only: 12/24 correct; all 24 outputs were valid JSON Boolean responses.
- Textual graph + question: 1/24 correct; 4 outputs were valid JSON, while 20 used an unquoted JSON-like object.
- Complete-family accuracy: 0/4 in each condition.

A separate, explicitly supplementary `relaxed_v1` score accepts only exact plain `YES`/`NO` or an exact unquoted `answer: true/false` object. It yields 12/24 in each condition. This does not replace or amend the strict score. It isolates the observed response-format failures while retaining semantic scoring separately.

Observed behavior is consistent with a strong positive-response bias: the image condition returned `yes` on 22/24 tasks, and graph and question-only responses were all true. These are response-pattern descriptions, not claims about internal reasoning. On this small development package, text and image conditions did not improve semantic accuracy over the 50% all-true baseline. Only four graph families are represented, so this remains exploratory.

## Phi-3.5 Vision adapter status

Phi-3.5 Vision loaded at pinned revision `12b77fb40b63a2c73c68243d3f767aab688a1b2a` and the processor constructed two 336 × 336 crops for the image request. Its three one-request smoke conditions still failed before generation on a missing `DynamicCache.get_usable_length` API. These are runtime errors, not model predictions. The adapter remains unqualified; a compatibility fix is being tested separately.

The model-facing package was answer-free. The owner key remained local and was used only by the scoring command. Independent human review is pending.

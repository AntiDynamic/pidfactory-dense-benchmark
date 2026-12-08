# Research positioning

[Documentation](README.md) · [Evidence](RESULTS.md)

PIDFactory combines typed process-graph synthesis, executable visual question programs and controlled interventions in a reproducible technical-diagram evaluation workflow. The contribution is the integrated factory and its engineering contracts, not a claim that graph-based question answering or counterfactual evaluation are new techniques.

## Related methods

| Research | Relevance |
| --- | --- |
| [CLEVR](https://cs.stanford.edu/people/jcjohns/clevr/) | Executable question programs and diagnostic reasoning categories |
| [GQA](https://cs.stanford.edu/people/dorarad/gqa/) | Structured scene graphs, answer distributions and question-level diagnostics |
| [VQA v2](https://openaccess.thecvf.com/content_cvpr_2017/html/Goyal_Making_the_v_VQA_2017_paper.html) | Complementary examples with different answers to reduce language priors |
| [VisionGraph](https://proceedings.mlr.press/v235/li24ab.html) | Distinguishing visual graph perception from graph reasoning |
| [GraphVerse](https://aclanthology.org/2026.emnlp-main.1989/) | Single-image and paired graph reasoning evaluation |
| [DRAGON](https://arxiv.org/abs/2604.25231) | Visual evidence localization beyond answer accuracy |
| [PID2Graph](https://zenodo.org/records/14803338) and [PIDQA](https://www.mdpi.com/2504-4990/7/2/39) | P&ID graph extraction and graph-backed question answering |

These references describe related approaches. PIDFactory does not claim to reproduce their datasets or metrics.

## Experimental design

The graph supplies reference answers and supports controlled changes in connectivity, direction and instrumentation relationships. Rendering variants test invariance under changed appearance. Question-only and neutral graph conditions provide separate diagnostic baselines. Finite intervention families support explicit reasoning about answer determinacy.

Capability labels describe intended operations rather than isolated causal abilities. Family quotas do not establish balanced answer classes, and structural complexity is not calibrated empirical difficulty. Generalization claims require appropriate held-out structure, independent review and sufficient sample sizes.

See the [generation guide](GENERATION.md), [evaluation protocol](../EVALUATION.md), [engineering reference](ENGINEERING_REFERENCE.md) and [research archive](evidence/README.md).

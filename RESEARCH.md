# Research references and engineering context

[Documentation home](docs/README.md) · [Product vision](docs/VISION.md)

**Research date: 2026-11-23.** Research links below were located and checked from official publisher/project pages where possible. Page structure, versions, and prices may change. Coding agent: reopen primary documentation, record exact versions and access dates, and distinguish what has been verified from what is an engineering proposal.

## 1. Methodological foundations

PIDFactory targets reusable, seed-driven generation of synthetic diagrams and questions with independently established answers, sufficient visual evidence, meaningful variation, and controlled multimodal evaluation. Key engineering criteria are repeatability, task validity, structural diversity and diagnostic usefulness. A trained generator, industrial certification, or interactive GUI is not required to establish the core methodology.

Keep credentials out of source, documentation, and model-facing packages. Use local secrets or environment variables.

## 2. Visual benchmark precedents and industry context

1. **Beyond the Caption** (published Sept 17, 2026): https://innodata.com/visual-reasoning-vlm-benchmark/ — describes seed-driven generation, six reasoning categories (rotation, reflection, matrix, counting, spatial, analogy), correct answers known by construction, carefully selected distractors, balanced answers, and analysis of failure modes. Important methodological transfer: reproducible variations, diagnostic contrasts, image-grounded truth, not sheer image quantity. The public article does not publish its full internal source code or cost accounting.
2. **Visual Reasoning dataset catalog:** https://innodata.com/off-the-shelf-datasets/catalog/visual-reasoning/ — image_ref/question/answer/solution style records, synthetic visual reasoning, avoiding text-only shortcuts. A company offering is not an official required data schema; our extension is documented in `TASKS_AND_DATA.md`.
3. **Multimodal Real-World Engineering catalog:** https://innodata.com/off-the-shelf-datasets/catalog/multimodal-real-world-engineering/ — visual engineering drawings and domain reasoning with expert review. Supports relevance, does **not** prove a specific internal P&ID customer requirement.
4. **AI benchmarks services:** https://innodata.com/benchmarks/ — model-specific diagnostic evaluation and reporting.
5. **Aircraft satellite-image assessment:** https://innodata.com/ai-aircraft-detection-from-space/ — practical example of visual evidence/interpretation differences and ambiguity risks.

## 3. Engineering standards and their **scope**

| Primary source | URL | Valid implication and limitations |
|---|---|---|
| ISO 15519-1:2010 | https://www.iso.org/standard/37547.html | General rules for process-industry diagrams, some content licensed |
| ISO 10628-1:2014 | https://www.iso.org/standard/51840.html | Classification/content/drafting of chemical/petrochemical flow diagrams |
| ISO 10628-2:2012 | https://www.iso.org/standard/51841.html | Graphical symbols for chemical/petrochemical diagrams; copyrighted full tables |
| ANSI/ISA-5.1-2024 | https://www.isa.org/standards-and-publications/isa-standards/isa-standards-committees/isa5-1 | Instrument/control symbols and identification; cannot reproduce full licensed tables |
| ISO 15519-2:2015 | https://www.iso.org/standard/54916.html | Measurement/control/actuation in process diagrams |
| ISO 14617-1/2:2025 | https://www.iso.org/standard/85641.html ; https://committee.iso.org/cms/live/live/en/sites/isoorg/contents/data/standard/08/33/83364.html | General graphical symbol rules/library; check appropriate industry applicability |
| DEXPI Specification 2.0.1 | https://dexpi.org/specification/2.0.1/html/index.html | Open CC BY 4.0 machine-readable P&ID exchange format, released Sept 30, 2026; detailed schema useful for graph semantics, not an automatic declaration of engineering safety |
| PIP PIC001 | https://pip.org/ | P&ID documentation criteria; verify current edition and access; generally licensed |
| IEC 62424 | https://webstore.iec.ch/en/publication/25442 | Process-control engineering representation and exchange; conditional |
| ISA-5.4 / ISA-5.2 | https://www.isa.org/standards-and-publications/isa-standards/isa-standards-committees/isa5-4 ; https://www.isa.org/standards-and-publications/isa-standards/isa-standards-committees/isa5-2 | Loop and binary logic supplementary references; not interchangeable with P&ID rules |
| ASME B31.3; API 520/521; IEC 61511 | https://www.asme.org/codes-standards ; https://www.api.org/products-and-services/standards ; https://webstore.iec.ch/en/publication/24241 | Physical piping, relief, safety system *design*; these require external calculations, cannot be inferred from a drawn symbol |

**Authority caveat:** There is NO complete public universal P&ID rulebook. Rules depend on applicable jurisdiction, owner standards, project type and stage; do not assert normative section text without accessing licensed standards. Keep each adopted rule linked to a documented source, scope, assumption, and test. Distinguish a rule *found* in a published owner specification from a rule our synthetic generator *chooses* to enforce.

## 4. Public owner P&ID drafting standards (useful, but NOT universal)

- SA Water TS 112: https://www.sawater.com.au/__data/assets/pdf_file/0019/51184/TS-112-Process-and-Instrument-Diagrams.pdf — publicly accessible example of drawing flow direction, symbols/legend, line coding, tags, continuation, revisions; owner-specific.
- Water Corporation DS81, 2026 revision: https://pw-cdn.watercorporation.com.au/-/media/WaterCorp/Documents/About-us/Suppliers-and-contractors/Resources/Design-standards/DS81---Process-Engineering---Design-Standard.pdf?hash=5A1CAB489A20975710D49A2D64193548&la=en&rev=f6fd3263f97e4d6cb1dd1785a9623460 — staged P&ID content checklists, piping, valves, tags, alarms, cross-sheet conventions; organization-specific.
- OSHA PSM rule (US-specific covered processes): https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.119 — industrial P&IDs may be part of required process-safety information; not a license to claim compliance of generated examples.

## 5. P&ID research and existing projects (novelty + limitations)

- **TopoPID-VQA, 2026** — https://arxiv.org/abs/2609.05880 — topology-heavy P&ID question answering; image-only visual models can struggle with connectivity. This is prior work, so basic P&ID connectivity QA is not wholly novel.
- **SynthPID, 2026** — https://arxiv.org/abs/2604.16513 — topology-preserving synthetic P&ID work. Evaluate methodology/availability/claim scope before citing specific results.
- **PIDQA** — https://www.mdpi.com/2504-4990/7/2/39 — P&ID VQA research; do not merely recreate a static dataset.
- **pyDEXPI** — https://www.pydexpi.org/usage/ — Python DEXPI models, graph/serialization, synthetic pattern composition. **No built-in approved patterns**; users provide pattern distribution. Its upstream license is **AGPL-3.0**: https://github.com/process-intelligence-research/pyDEXPI . Do not add as dependency without explicit licensing decision.
- **ELK layered layout:** https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html — orthogonal routing/port constraints supported; not itself a semantic P&ID validator.
- **Graphviz orthogonal routing caveat:** https://graphviz.org/docs/attrs/splines/ — port and label limitations in orthogonal mode; avoid using its line output as ground truth.
- **CLEVR research precedent** — https://cs.stanford.edu/people/jcjohns/clevr/ — controlled synthetic scenes and compositional questions; note that it is not specific to P&IDs.

## 6. Documented facts vs our proposed features

**Documented:** Established synthetic visual benchmark methods emphasize meaningful variation and construction-derived reference answers. P&ID drawing and instrument conventions exist. DEXPI is open. pyDEXPI provides components for P&ID model work, subject to its license.

**Our engineering proposal:** Port-typed graph grammar, independent geometry-to-semantics checker, paired counterfactual questions, performance breakpoints and a reproducible stratified evaluation harness. These are PIDFactory's engineering choices; consult the linked sources for their actual scope.

## 7. Research to perform before claiming completeness

- Acquire/apply legally available authoritative clauses and relevant owner symbols; map each rule to exact document, edition, section, scope, exception and test, keeping quotation to licensed permissions.
- Ask a qualified P&ID domain reviewer to examine representative patterns if feasible; label unreviewed patterns as synthetic/educational.
- Audit synthetic-to-real gap with properly licensed drawings only; don't claim generalization based solely on vector drawings.
- Verify actual image readability at model inference resolution, not only an SVG zoomed into a desktop screen.
- Verify every provider SDK/model and pricing before enabling live calls; keep all volatile prices out of benchmark code.

## 8. M17 source status (checked 2026-11-29)

The source editions and access limits are recorded in
[`docs/ENGINEERING_REFERENCE.md`](docs/ENGINEERING_REFERENCE.md). Confirmed
catalogue metadata includes DEXPI 2.0.1 (released 2026-09-30), ISO 10628-1:2014
(confirmed 2026), ISO 10628-2:2012 (confirmed 2024), ISO 15519-1:2010,
ISO 15519-2:2015, ISO 14617-1/-2:2025, and ANSI/ISA-5.1-2024. Catalogue scope
does not expose full normative clauses. ISO/ISA references therefore support
source discovery and scope only until licensed text is reviewed under suitable
authorization. The Water Corporation DS81 is an owner-specific, copyrighted
public reference; SA Water TS112's own notice restricts reproduction and
intended use. PIP's reviewed public site describes its role but exposes no
technical practice text. None of these sources establishes PIDFactory
conformance.

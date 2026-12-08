# P&ID rule catalogue for synthetic visual evaluation — source-traceable, scoped

[Documentation home](docs/README.md) · [Product vision](docs/VISION.md)

> This document defines design and acceptance contracts, including proposed capabilities. For demonstrated behavior, use the current source and [research evidence](docs/RESULTS.md); do not interpret every specification as implemented.

This file lists **candidate checks**, not a verbatim reproduction of ISO/ISA standards and NOT a certification standard. A rule marked `M` is mandatory **for this factory's declared v1 scope**, not universally mandated by industry. `C` is conditional on a selected pattern/convention, `E` requires external engineering/design-basis evidence, `B` is a benchmark-specific constraint. Every implemented rule must log a structured `rule_id`, scope, provenance, version, pass/fail/skip and reason. Read `RESEARCH.md` for source URLs.

**Source short names:** `ISO-10628`=ISO 10628-1/-2; `ISA-5.1`=ANSI/ISA-5.1:2024; `ISO-15519`=ISO 15519-1/-2; `DEXPI`=DEXPI Specification 2.0.1; `OWNER`=published SA Water TS112 and Water Corporation DS81 (illustrative owner-specific practice, NOT global law); `DESIGN`=external process/pressure/safety engineering; `FACTORY`=our own reproducible benchmark acceptance policy.

## 0. First decide scope before validating

- Record `drawing_standard_profile`, `symbol_legend_version`, `industry_domain`, `process_assumptions`, `plant_context`, `drawing_stage`, `question_answerability_profile` in manifest.
- For v1, default to **synthetic schematic process/utility diagrams**, small process patterns, explicitly defined original symbols, no real safety approval. No universal requirement to show all items.
- Separate source type: standard description, published owner rule, engineering assumption, internal benchmark rule. Do not call the latter 'ISO-mandated'.
- Every skipped conditional rule must state why not applicable. A rule with no auditable source must be labeled `project_assumption`.

## A. Document, drawing, identity and format (ISO-15519, ISO-10628, OWNER)

| ID | Candidate check | Level |
|---|---|---|
| DOC-01 | Unique drawing ID and declared synthetic/test scope | M |
| DOC-02 | Drawing title, process-family label, legend/profile version | M |
| DOC-03 | Seed, generator revision, pattern IDs preserved in metadata | B |
| DOC-04 | Revision/version metadata unambiguous across all artifacts | M |
| DOC-05 | All sheets have consistent drawing/sheet references | C |
| DOC-06 | Off-page continuity references resolve to actual endpoint/sheet | C |
| DOC-07 | Modification/existing/demolition statuses disambiguated if used | C |
| DOC-08 | Clear separation of title, legend, process area and notes | M |
| DOC-09 | No conflicting symbol definitions inside a single profile | M |
| DOC-10 | Project drawing stage, boundary and purpose labeled | M |
| DOC-11 | Drawing is NOT represented as a scale drawing | M |
| DOC-12 | 'SYNTHETIC — NOT FOR ENGINEERING USE' visibly displayed | M |

## B. Symbol vocabulary and visual semantics (ISO-10628, ISO-14617, ISA-5.1)

| ID | Candidate check | Level |
|---|---|---|
| SYM-01 | Every rendered symbol has a defined semantic type | M |
| SYM-02 | Each used symbol has a documented meaning in adopted legend/profile | M |
| SYM-03 | Symbol shapes are consistent for same equipment/function | M |
| SYM-04 | Valve and pump variants are distinguishable if questions depend on them | B |
| SYM-05 | Actuator representation distinct from valve body, if present | C |
| SYM-06 | Arrowheads don't unintentionally redefine component semantics | M |
| SYM-07 | Image orientation cannot silently change non-rotatable symbol meaning | M |
| SYM-08 | Any user-defined symbol carries visible/documented legend definition | C |
| SYM-09 | Symbol overlaps cannot create a second false object | M |
| SYM-10 | Schematic line styles are distinct and documented | M |
| SYM-11 | Licensed standard glyphs copied only with appropriate rights | M |

## C. Graph objects, ports, physical connectivity (DEXPI, ISO-10628, FACTORY)

| ID | Candidate check | Level |
|---|---|---|
| GRF-01 | Component IDs and port IDs are unique in scope | M |
| GRF-02 | Edges terminate on existing, compatible ports or explicit junctions | M |
| GRF-03 | Process piping, signals and annotations are separate edge classes | M |
| GRF-04 | Piping must not connect directly to a signal-only port | M |
| GRF-05 | No undefined/free floating edge endpoint except intentional off-page terminal | M |
| GRF-06 | Junction is a first-class node, never inferred from mere pixel crossing | M |
| GRF-07 | Pipe crossings without connected junction do NOT merge graph paths | M |
| GRF-08 | Allowed port occupancy/fan-out based on explicit component contract | M |
| GRF-09 | Branching requires an explicit permitted junction or tee | M |
| GRF-10 | Fluid direction exists only if specified by design convention/arrow | M |
| GRF-11 | No process-flow path traverses instrument signal edges | M |
| GRF-12 | Graph paths are traced only over relevant edge classes | M |
| GRF-13 | The graph includes all question-relevant visible connections | B |
| GRF-14 | Edges and ports have canonical, reproducible ordering | B |
| GRF-15 | Intended isolation is represented as a real structure, not coordinate gap alone | M |
| GRF-16 | Unused ports are either permissible or cause explained rejection | C |
| GRF-17 | Multi-sheet connection continuity is explicitly represented | C |

## D. Equipment, process-pattern plausibility (ISO-10628, OWNER, DESIGN)

| ID | Candidate check | Level |
|---|---|---|
| EQ-01 | Component type and role declared (vessel, pump, exchanger, etc.) | M |
| EQ-02 | Supported components expose named compatible ports | M |
| EQ-03 | No arbitrary disallowed pump nozzle/valve attachment | M |
| EQ-04 | Components attached according to an approved *pattern contract* | M |
| EQ-05 | Equipment tag reliably identifies one intended item | M |
| EQ-06 | Diagram shows exact number of objects represented by structured graph | M |
| EQ-07 | Equipment type and connection meaning don't contradict each other | M |
| EQ-08 | Different phases/services require explicit compatibility assumptions | E |
| EQ-09 | Directional equipment port roles preserved when known | M |
| EQ-10 | Duty/standby labels require actual declared duty/standby relationship | C |
| EQ-11 | Heat exchanger multiple streams are not accidentally joined | C |
| EQ-12 | Pump suction/discharge routes follow approved educational process patterns | C |
| EQ-13 | Maintenance access, drain/vent and isolation require design basis before declaring omissions invalid | E |
| EQ-14 | Relief/safety design cannot be certified from icon presence | E |
| EQ-15 | Engineering plausibility review status recorded per pattern | B |
| EQ-16 | Unknown process attributes are represented as unknown, not default safe | M |

## E. Process piping, fittings and utility lines (ISO-10628, OWNER, DESIGN)

| ID | Candidate check | Level |
|---|---|---|
| PIPE-01 | Pipe type/service assigned if line question depends on it | B |
| PIPE-02 | Every depicted branch/continuation corresponds to structured relationship | M |
| PIPE-03 | Flows shown by arrow reflect declared direction, not imagined operation | M |
| PIPE-04 | Line size/material/class labels consistent with declared line attributes | C |
| PIPE-05 | Size changes have reducer/transition marker when required by adopted profile | C |
| PIPE-06 | Spec breaks and pipe class transitions identified when represented | C |
| PIPE-07 | Valve placement splits/traverses line graph correctly | M |
| PIPE-08 | Vents/drains/samples connected to correct process segment | C |
| PIPE-09 | Insulation/tracing/crossing styles represented only if in chosen profile | C |
| PIPE-10 | Line number formatting complies with chosen *owner profile* only | C |
| PIPE-11 | Off-sheet continuation references not treated as graph dead ends | C |
| PIPE-12 | Crossing/branch geometry is unambiguous at output pixel size | M |
| PIPE-13 | Relevant nozzles and tees have consistent semantics | M |
| PIPE-14 | Pipe segment physical lengths are **not** inferred from SVG lengths | M |
| PIPE-15 | A closed valve state is not inferred unless explicitly given | M |

## F. Valves, actuator states, bypasses (ISO-10628, ISA-5.1, OWNER)

| ID | Candidate check | Level |
|---|---|---|
| VAL-01 | Valve symbol has correct declared type for adopted legend | M |
| VAL-02 | Two process ports correctly inserted in pipeline for inline valve | M |
| VAL-03 | Check-valve orientation indicated where direction relevant | C |
| VAL-04 | Actuator kind and control signal represented only if declared | C |
| VAL-05 | `normal_state`, `fail_state` and `current_state` are distinct optional fields | M |
| VAL-06 | Missing state remains `unknown`; no current-flow inference | M |
| VAL-07 | Bypass path uses actual alternative process edges and junctions | M |
| VAL-08 | A bypass question specifies whether it is 'depicted route' or 'operationally open' | B |
| VAL-09 | Valve fail action only asked when explicit diagram annotation exists | B |
| VAL-10 | Positions of control devices match declared control relationships | C |

## G. Instrument tags and measurement (ISA-5.1, ISO-15519-2, OWNER)

| ID | Candidate check | Level |
|---|---|---|
| INST-01 | Instrument function (pressure, temperature, etc.) encoded correctly in chosen profile | M |
| INST-02 | Tag uniqueness/shared loop numbering obeys declared scheme | M |
| INST-03 | Instruments tie to intended measurement point, equipment or process line | M |
| INST-04 | Instruments don't attach as fluid pipes when they carry signals only | M |
| INST-05 | Transmitter, indicator, controller and alarm functions are disambiguated | M |
| INST-06 | Unusual identification letters defined in legend | C |
| INST-07 | Field/control-room/other location conventions supplied where used | C |
| INST-08 | Instrument measurement/scale values explicit before numerical Q&A | B |
| INST-09 | The same tag isn't printed on an unrelated element | M |
| INST-10 | Signal source and destination are consistent with instrument roles | M |
| INST-11 | Missing instrument range is not assumed to be zero or nominal | M |

## H. Control signals and loops (ISA-5.1, ISO-15519-2, IEC 62424)

| ID | Candidate check | Level |
|---|---|---|
| CTRL-01 | Process piping distinct from electrical/pneumatic/logical signal line styles | M |
| CTRL-02 | Each shown controller has explicit related signal/function nodes | C |
| CTRL-03 | Signal paths do not imply process-fluid reachability | M |
| CTRL-04 | Indicator is not automatically a controller | M |
| CTRL-05 | Alarm is not automatically a shutdown action | M |
| CTRL-06 | Control-loop relationship is queryable independent of placement | M |
| CTRL-07 | Control final element maps to intended control function | C |
| CTRL-08 | Complex cascade/feedforward relationships only created from vetted patterns | C |
| CTRL-09 | Instrument connections remain visible and nonambiguous | M |
| CTRL-10 | Unsupported detailed controller math never inferred from the drawing | B |

## I. Safety/relief and conditions requiring external evidence (API, IEC 61511, DESIGN)

| ID | Candidate check | Level |
|---|---|---|
| SAFE-01 | Relief/safety devices labeled according to declared profile if used | C |
| SAFE-02 | Set pressure is only answerable if printed explicitly | B |
| SAFE-03 | Engineering adequacy/sizing never inferred from relief symbol alone | E |
| SAFE-04 | Interlock input/output association only asked if visible and defined | B |
| SAFE-05 | Do not infer SIL, HAZOP acceptability, design adequacy or plant safety | E |
| SAFE-06 | Missing operating conditions remain unknown | E |
| SAFE-07 | Pressure, temperature, fluid and material suitability require external design basis | E |
| SAFE-08 | Drafts may be structurally valid but not approved for operations | E |

## J. Rendering, routing, text and image evidence (ISO-15519, OWNER, FACTORY)

| ID | Candidate check | Level |
|---|---|---|
| VIS-01 | SVG has well-formed dimensions/viewbox; PNG decoded and nonblank | B |
| VIS-02 | Every required component symbol lies within canvas and is unclipped | B |
| VIS-03 | Question-relevant tags are readable at **test PNG** resolution | B |
| VIS-04 | Text boxes don't overlap other tags or important lines | B |
| VIS-05 | Intentionally routed pipe segments terminate at correct visible ports | M |
| VIS-06 | **No accidental junction** from overlapping/intersecting segments | M |
| VIS-07 | A real junction is explicitly represented using profile convention | M |
| VIS-08 | Signal and process line styles visibly distinguishable | M |
| VIS-09 | Legend contains all nonstandard symbol/line definitions | B |
| VIS-10 | Arrows don't obscure valve/instrument tags or junctions | B |
| VIS-11 | Image crop, compression, text and stroke widths remain sufficient | B |
| VIS-12 | Layout-only variation cannot change semantic graph connections | B |
| VIS-13 | Meaning-changing graph edit is also visible in rendered artifact | B |
| VIS-14 | Detect parallel/collinear overlaps that visually merge distinct wires/pipes | B |
| VIS-15 | Anchor/junction positions inspected from generated SVG geometry, not just source graph | B |
| VIS-16 | Font availability and fallback accounted for on Windows/Linux | B |
| VIS-17 | Rendering engine and raster version recorded for reproducible PNG hashes | B |
| VIS-18 | No title block, text or filename leaks the reference answer | B |
| VIS-19 | At least one human-reviewed sample per pattern/visual profile before calling it verified | B |

## K. Question, answer, and benchmark integrity (FACTORY)

| ID | Candidate check | Level |
|---|---|---|
| QA-01 | Each question names an explicit tested visual capability | B |
| QA-02 | Reference answer computed from structured data with executable oracle | B |
| QA-03 | Required evidence is visible at evaluation resolution | B |
| QA-04 | No hidden-only facts (e.g. operating state not displayed) | B |
| QA-05 | Question has unique reference answer or a documented accepted-answer set | B |
| QA-06 | For yes/no tasks, both answer classes represented across benchmark | B |
| QA-07 | Graph path query uses only correct physical edge class and assumptions | B |
| QA-08 | Distractors don't create ambiguous alternate valid answers | B |
| QA-09 | Independently cross-check selected answer types with second oracle | B |
| QA-10 | Wrong/incomplete rendering rejects task instead of trusting graph oracle | B |
| QA-11 | Identical source graph with varied layout preserves answer (metamorphic test) | B |
| QA-12 | Minimal graph counterfactual produces appropriately changed answer | B |
| QA-13 | Text-only baseline flags shortcuts and answer leakage | B |
| QA-14 | Repeated near-duplicate graphs/questions are detected | B |
| QA-15 | Distinct question types, difficulty, and graph structures covered | B |
| QA-16 | Exact seeds/config/schema versions included; deterministic identity | B |
| QA-17 | Track invalid/rejected tasks and explain why | B |
| QA-18 | Source/model under evaluation never sets its own reference answer | B |
| QA-19 | Strong/weak model claims only from actual measured outputs | B |
| QA-20 | Distinct diagrams counted separately from questions per diagram | B |
| QA-21 | Image-only and privileged structured-graph baselines kept separate | B |
| QA-22 | No training/test split leakage; holdout seeds separated from development | B |

## L. Example source-to-rule trace table

| Rule | Source authority | Code test to implement | Evidence to record |
|---|---|---|---|
| GRF-07 | DEXPI semantics + project image convention | cross lines at same x/y with NO junction; BFS must not connect | graph trace and SVG geometry trace |
| CTRL-03 | ISA-5.1/ISO-15519 conceptual distinction | direct signal edge must not make physical reachability true | edge-type filtered oracle |
| INST-02 | ISA-5.1 / chosen tag profile | conflicting function/loop tags rejected | tag-validation error |
| VIS-12 | our benchmark requirement | rerender same graph, test invariance of reference answers | pair manifest and answer hashes |
| QA-10 | saved-artifact validity requirement | deliberate broken SVG connection must cause rejection | validation failure report |
| SAFE-05 | engineering/design scope (IEC 61511) | safety claim question rejected as unsupported | `unsupported_external_evidence` |

## Explicit NOT universal or not checkable from drawing alone

- 'All drawings must flow left-to-right' — may be project convention, not worldwide hard law.
- 'Every pressure device requires a relief valve' — needs engineering hazard/sizing basis; not a universal chart-pattern rule.
- 'Every valve has a known open/closed state' — false; symbol alone cannot establish current state.
- 'Every crossing is a junction' — false; use declared convention.
- 'Every similar loop number is an error' — sharing can be legitimate.
- 'Any graph accepted by the model is a physically valid plant' — false, plausibility requires external review.
- 'An arrow/connection proves actual operating flow' — false; depict design direction/route, not real-time status.

**Historical implementation request:** this was the original request for a machine-readable rule representation. The current audited subset is now recorded in [`docs/RULE_TRACEABILITY.json`](docs/RULE_TRACEABILITY.json), with its implementation and candidate scope explained in the M17 status section below. The broader historical tables above remain candidate checks; they are not all implemented.

## M17 status: source-traceable current rules and candidates

The historical tables above are candidate checks and must not be read as evidence
that every item is implemented or normative. The current audited subset is in
[`docs/RULE_TRACEABILITY.json`](docs/RULE_TRACEABILITY.json); the engineering
scope and concrete model gaps are in
[`docs/ENGINEERING_REFERENCE.md`](docs/ENGINEERING_REFERENCE.md). These records
separate current project validity rules from external references, owner-specific
conventions, assumptions, and future candidates. Do not label PIDFactory
ISO/ISA/DEXPI compliant.

Current M17 additions enforce the directed port-role contracts of the existing
synthetic profile and require the existing vessel measurement association to
terminate at a pressure-transmitter measurement port. These are
`benchmark_profile_rule`s. They are not attributed to a particular ISO, ISA,
DEXPI or Water Corporation clause.

M18 adds two `expanded_v2` synthetic motifs, a typed equipment-stage rewrite,
shortest-route segment counts, and branch-length comparison questions/oracles. Their scope and
current measured evidence are recorded in
[`docs/GRAMMAR_EXPANSION.md`](docs/GRAMMAR_EXPANSION.md). The legacy profile
remains pinned as the default.

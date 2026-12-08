# Engineering reference and scope

Access date for the web references below: 2026-11-29. This document records
source metadata and high-level applicability; it does not reproduce licensed
standards content or certify PIDFactory diagrams.

## Sources consulted

| Source | Edition/status checked | Relevance and limits |
| --- | --- | --- |
| [DEXPI specification](https://dexpi.org/specification/2.0.1/html/index.html) | DEXPI 2.0.1; the official page says released 2026-09-30; CC BY 4.0 | Open engineering information model with Core, Plant and Process models and a reference P&ID. Useful as a target for future interchange and relationship mapping. It is not a guarantee that a project-owned renderer uses industry graphical conventions. Attribute-level normative constraints have not been fully audited. |
| [pyDEXPI](https://www.pydexpi.org/) and [usage guide](https://www.pydexpi.org/usage/) | Local reference checkout 2.1.0; official documentation describes 2.0.1 model read/write | Provides typed Pydantic models, DEXPI XML/JSON import and export, graph queries, validation, visualization and synthetic-P&ID support. The project currently needs deterministic graph-grounded tasks more than interchange; no dependency was added. The local checkout is AGPL-3.0; adoption remains subject to the repository's licensing record and an integration benefit. |
| [ISO 10628-1](https://www.iso.org/standard/51840.html) | ISO 10628-1:2014, Edition 1; official catalogue reports confirmed 2026-06-18 | Scope metadata covers classification, content, representation and drafting rules for flow diagrams in chemical and petrochemical industry. The standard text is not locally available or audited, and it is not a P&ID-only compliance checklist. |
| [ISO 10628-2](https://www.iso.org/standard/51841.html) | ISO 10628-2:2012, Edition 1; confirmed 2024 | Scope metadata identifies graphical symbols for diagrams in the chemical and petrochemical industry and its relationship to the ISO 14617 series. Symbol tables were not copied or implemented from this paid standard. |
| [ISO 15519-1](https://www.iso.org/standard/37547.html) | ISO 15519-1:2010, Edition 1; official catalogue records a 2021 confirmation and a new review in 2026 | General rules and guidance for preparation and presentation of process-industry diagrams. No detailed clauses are asserted here. |
| [ISO 15519-2](https://www.iso.org/standard/54916.html) | ISO 15519-2:2015, Edition 1; official catalogue says it was under review in 2026 | Scope is representation of measurement, control and actuation in process-industry diagrams. The text is not locally available or audited. |
| [ISO 14617-1](https://www.iso.org/standard/85641.html) and [ISO 14617-2](https://www.iso.org/standard/83364.html) | Parts 1 and 2, 2025 editions | Part 1 covers general symbol-preparation rules; Part 2 is a graphical-symbol library for industrial components and processing, excluding measurement/control functions and electrotechnical objects. Paid symbol tables were not used. |
| [ISA5.1 official page](https://www.isa.org/standards-and-publications/isa-standards/isa-standards-committees/isa5-1) | Current publication listed: ANSI/ISA-5.1-2024 | ISA describes a uniform instrument/system designation including symbols and an identification code. ISA's page also prohibits input of its IP into AI systems. No standard text, figures, or derived code tables were used. Only the public page's scope/edition metadata was consulted; detailed ISA rule work requires authorized human review and access. |
| [Water Corporation DS81](https://pw-cdn.watercorporation.com.au/-/media/WaterCorp/Documents/About-us/Suppliers-and-contractors/Resources/Design-standards/DS81---Process-Engineering---Design-Standard.pdf?hash=967384F00E9D9BEF5AF2AA9DE3DF1BFB&la=en&rev=02f7847c20a645e7b05d1ce1b7b6d9f1) | Process Engineering Design Standard, Ver 1 Rev 7, ©2026; official design-standards page lists it | Owner-specific requirements. Sections 1.1–1.3 describe scope and precedence; §§5.5–5.6 cover equipment/instrument identification; §5.10 covers instrumentation symbols; §5.11 covers pipe identification and pressure information. Publicly accessible but copyrighted; this project links rather than republishes its tables or drawings. It is not universally applicable outside Water Corporation assets. |
| [SA Water TS112](https://www.sawater.com.au/__data/assets/pdf_file/0019/51184/TS-112-Process-and-Instrument-Diagrams.pdf) | Revision 2.0, 2015-12-16 (as printed in the PDF) | Useful for identifying an owner-profile reference, but the document's own front matter restricts reproduction and says it is for intended-recipient private use. Its symbol sheets and detailed rules are not adopted, copied, or redistributed here. Obtain permission/current controlled copy before using it as an implementation basis. |
| [PIP](https://pip.org/) | Current public site checked 2026-11-29 | Describes member-developed common practices across process-industry engineering disciplines. The detailed practices are not publicly available in the reviewed source, so no PIP requirement is claimed. |

## What PIDFactory currently models

The graph has nine component types: vessel, pump, manual valve, control valve,
heat exchanger, inlet boundary, outlet boundary, pressure transmitter and
controller. It has explicit ports with process/signal media and coarse roles,
three edge kinds (process pipe, measurement association, control signal), and
first-class process junctions. Graph reachability uses process pipes only.

The renderer uses a project-owned simplified legend: solid black process pipe,
green dotted measurement association, blue dashed control signal, filled-dot
junction, open-circle nonconnection crossing, and double-bar off-page boundary.
Manual and control valves share a basic body glyph; control-valve actuation is a
separate visual cue. The exchanger is explicitly single-circuit. The
pressure-transmitter and controller shapes are simplified benchmark glyphs.

## Concrete gaps and limits

- `Port` models direction/media but not a DEXPI nozzle/port object with process
  connection identity, subtag, nominal size, pressure class, or a documented
  nozzle function. These graphs are not DEXPI serialization.
- `Connection.service` is free text; lines have no line number, size, material,
  pressure class, insulation, heat tracing, or specification-break model. The
  public Water Corporation DS81 illustrates that these are real drawing details
  in that owner's profile, but PIDFactory does not claim its drawings meet them.
- Instrument tags are arbitrary unique strings. There is no configured
  identification profile, process-area/location code, loop numbering, measured
  variable, instrument range, unit, alarm or controller mode model.
- A dotted vessel-to-pressure-transmitter association is a synthetic abstraction
  of a measurement relationship. It does not model a physical tap/nozzle,
  impulse line, sensor construction, or process connection.
- A dashed connection records topology and input/output role, not whether the
  signal is electrical, pneumatic, digital, networked, or otherwise. No PLC,
  logic solver, alarm, interlock, SIS, or function-block behavior is represented.
- Off-page bars identify a synthetic boundary only. No drawing number,
  continuation identifier, line tag or remote endpoint is present.
- The only valve state is a string attribute whose current value is `unknown`;
  no open/closed/fail-state or operating behavior is inferred by the oracle.
- No process fluid composition, pressure/temperature, hydraulic sizing,
  materials, relief adequacy, HAZOP/SIL claim, design approval, or plant-safety
  conclusion is supported.

The present target is a reproducible visual-reasoning benchmark using simplified
engineering-grounded semantics. The diagrams are not equipment schedules,
construction documents, operating P&IDs, or process designs.

## Expanded grammar profile (M18)

`expanded_v2` adds a multi-stage connectivity motif and a parallel equipment
motif with a two-stage exchanger/vessel branch compared with a pump branch. The `insert_equipment_stage`
rewrite subdivides a compatible process connection with a vessel or the existing
single-circuit exchanger abstraction. These are controlled graph structures for
visual questions. They do not model process conditions, equipment selection,
utility circuits, operating mode, or engineering approval. See
[`docs/GRAMMAR_EXPANSION.md`](GRAMMAR_EXPANSION.md) for measured topology
comparison and rendering evidence.

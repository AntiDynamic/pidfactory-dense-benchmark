# Industrial diagram reference profile

This note records structural design guidance for the synthetic `industrial_dense`
profiles. It is not a claim that the generated drawings comply with DEXPI or an
industrial drafting standard.

## Sources reviewed

| Source | Use in this project | Reuse constraint |
| --- | --- | --- |
| [DEXPI 2.0.1 reference drawing and XML](https://dexpi.org/specification/2.0.1/html/appendix/reference_pid.html) | Inspect explicit equipment, ports, nozzles, piping networks, junctions, boundary connectors, and instrumentation objects. | Reference asset is separately licensed; no source drawing or symbols are copied into generated artifacts. |
| [PID2Graph dataset](https://zenodo.org/records/14803338) | Inspect the distinction between symbol records, connection geometry, connector nodes, and drawing-boundary nodes. | The archive is about 9.3 GB and has mixed source provenance/licenses. It was not downloaded or incorporated. |
| [SynthPID (2026)](https://arxiv.org/html/2604.16513v1) | Review seed-based structural perturbation and the importance of structural diversity over tag-only variation. | Used as methodological context, not as source code or diagram assets. Its task is P&ID digitization, not VLM reasoning. |
| [pyDEXPI](https://github.com/process-intelligence-research/pyDEXPI) | Review an object model with explicit components, ports, pipe connections, measurement and signal relationships. | Repository is AGPL-3.0; its code is not imported into PIDFactory. |
| [DEXPI reference model](https://dexpi.org/specification/2.0.1/html/index.html) | Ground the distinction between physical equipment and diagram/piping objects. | Specification is used as a reference, not claimed as an implemented conformance target. |
| [ELK Layered](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html) | Assess hierarchical placement, ports, compound graphs, and orthogonal routing as possible layout concepts. | No ELK dependency is currently introduced. |
| [libavoid](https://www.adaptagrams.org/documentation/libavoid.html) | Assess obstacle-avoiding connector routing. | No native dependency is currently introduced; its C++ integration cost is not justified by this profile alone. |

## DEXPI reference-drawing inventory

The public DEXPI reference XML was inspected locally for this analysis and was
not copied into the repository. The drawing distinguishes physical equipment
from piping and instrumentation drawing objects. A coarse inventory found:

- 8 process chambers, 1 centrifugal pump, 1 reciprocating pump, 1 tank, and 2
  heat exchangers (one plate and one tubular).
- 17 process nozzles, plus instrument/access nozzles.
- 29 pipe objects, 23 piping-network-segment objects, 11 piping-network-system
  objects, and 62 piping-node objects. These are drawing/network structures,
  not 62 additional physical equipment items.
- 5 pipe tees and 2 direct-pipe-connection objects.
- 4 process-instrumentation functions, 3 measurement lines, 3 signal-conveying
  lines, 3 actuating systems, 3 controlled actuators, and 3 valve references.
- 2 drawing boundary connectors.

These counts describe one reference sheet only. They are not population
statistics or required ratios. The important modeling lesson is that equipment,
nozzles, pipe segments, junctions, and signals are different semantic objects.
Collapsing every attachment to an equipment owner can create false paths,
especially through multi-circuit equipment.

## Generation implications

1. Vary the region graph and port-level connectivity before randomizing tags.
2. Preserve distinct exchanger circuits and explicit internal transitions.
3. Model shared headers and junctions explicitly rather than treating each
   pipe segment or junction as equipment.
4. Generate measurement and control relationships independently from process
   paths, then verify that each line reaches its declared visible port.
5. Use hierarchical region placement and reserved routing corridors; retain
   PIDFactory's strict saved-SVG and raster checks as hard gates.
6. Track graph topology, relevant witness topology, and layout diversity
   separately. Different labels do not constitute different structures.

The reviewed reference set is small and heterogeneous. It provides design
examples, not a statistically representative description of all P&IDs.

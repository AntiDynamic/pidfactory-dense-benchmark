# Tasks and data

[Documentation](docs/README.md)

A benchmark task binds a rendered diagram to a question, a scalar reference answer and executable provenance. The owner-side record is serialized as JSONL using [BenchmarkTask](src/pidfactory/task_schema.py).

## Question operations

| Family | Operation |
| --- | --- |
| count | Count a specified set of depicted components |
| tag | Identify a component's printed tag |
| direct | Test a direct connection |
| path | Determine directed or constrained reachability |
| bypass | Determine whether a route avoids a component |
| branch | Reason about split or merge structure |
| instrument | Associate a measurement with equipment or a route |
| control | Follow a control relationship |
| crossing | Distinguish a junction from a nonconnecting crossing |

The executable program and arguments determine the actual operation. Capability IDs in [capabilities.py](src/pidfactory/capabilities.py) describe the intended reasoning probe and can overlap; they are not proof that one capability has been isolated.

## Record contract

| Field | Purpose |
| --- | --- |
| schema_version, task_id, diagram_id | Version and stable identity |
| image_ref, question | Diagram reference and task prompt |
| answer, answer_type, accepted_answers, solution | Owner-side reference answer |
| question_family, capability_ids, primary_capability_id, secondary_capability_ids | Task grouping and capability labels |
| oracle | Program ID, arguments and supporting semantic IDs |
| visual_evidence | Declared regions and graph evidence |
| difficulty | Structural proxies, not calibrated model difficulty |
| validation, provenance | Acceptance checks, source and artifact identity |
| pair_id, pair_type | Optional controlled variant identity |

Supported answer types include Boolean, integer, tag and tag sequence. The Python schema and executable oracle registry are authoritative for serialized details.

## Dataset construction

Keep variants of the same graph or intervention family in the same split. If evaluating unseen structures, group by typed topology rather than semantic hash alone. A seed or tag change is not enough to establish structural novelty.

Freeze the input manifest before model inference. Keep generation and scoring artifacts under owner control. A model-facing package contains only allowlisted inputs with neutral identifiers; reference answers, solution text, oracle arguments, graph data and source mappings stay separate.

## Saved run

```text
runs/<run>/
  manifest.json
  tasks.jsonl
  graphs/
  diagrams/
  pairs/ and pairs.jsonl
  validations/
  visual_quality.json
  validation_report.json
  evaluations/
  report/
```

The manifest contains generation settings, counts, diversity, provenance and artifact hashes. Evaluation and report directories are created by their respective commands. Exact filenames and optional fields are governed by the run's version.

See [validation](VALIDATION.md) for acceptance and [evaluation](EVALUATION.md) for model-facing contracts.

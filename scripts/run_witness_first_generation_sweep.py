#!/usr/bin/env python3
"""Replay saved synthesis requests with witness-first route construction."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pidfactory.advanced_synthesis import synthesize_witness_first_route_family
from pidfactory.domain.composition import WitnessFirstSpec
from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.validate import validate_graph

ROOT = Path(__file__).resolve().parents[1]
BASELINE_FILES = (
    ROOT / "docs/evidence/advanced_composition_rejections_v1/manifest.json",
    ROOT / "docs/evidence/advanced_composition_rejections_v1/equipment_budget_sweep.json",
)


def _requests() -> list[dict[str, Any]]:
    requests: list[dict[str, Any]] = []
    for source in BASELINE_FILES:
        manifest = json.loads(source.read_text(encoding="utf-8"))
        for candidate in manifest["rejected_layout_candidates"]:
            requested = candidate.get("requested")
            if not isinstance(requested, dict):
                continue
            bounds = requested["equipment_count"]
            requests.append(
                {
                    "source_manifest": str(source.relative_to(ROOT)),
                    "seed": candidate["seed"],
                    "route_count": requested["route_count"],
                    "min_equipment_count": bounds[0],
                    "max_equipment_count": bounds[1],
                    "previous_reason": candidate["reason"],
                }
            )
    return requests


def run_sweep(output: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    (output / "graphs").mkdir(exist_ok=True)
    (output / "questions").mkdir(exist_ok=True)
    records = []
    for index, request in enumerate(_requests(), start=1):
        seed = request["seed"]
        stem = f"case-{index:02d}-s{seed}-r{request['route_count']}"
        result: dict[str, Any] = {
            **request,
            "stem": stem,
            "construction": "witness_first_constraints_v1",
            "stages": {
                "graph_construction": False,
                "graph_validation": False,
                "question_contract": False,
            },
        }
        try:
            example = synthesize_witness_first_route_family(
                12000 + seed,
                WitnessFirstSpec(
                    route_count=request["route_count"],
                    min_equipment_count=request["min_equipment_count"],
                    max_equipment_count=request["max_equipment_count"],
                    min_parallel_depth=2,
                    max_parallel_depth=4,
                    seed=seed,
                ),
            )
            result["stages"]["graph_construction"] = True
            graph = example.graph
            report = validate_graph(graph)
            result["stages"]["graph_validation"] = report.ok
            result["graph_validation_failures"] = report.failed_codes()
            paths = enumerate_process_paths(
                graph,
                example.family.questions[0].arguments["source_id"],
                example.family.questions[0].arguments["target_id"],
                max_paths=128,
            )
            answers = [question.answer for question in example.family.questions]
            result["achieved"] = {
                "route_count": len(paths),
                "equipment_count": example.graph.metadata["witness_first_contract"][
                    "achieved_equipment_count"
                ],
                "parallel_depth": example.graph.metadata["witness_first_contract"][
                    "achieved_parallel_depth"
                ],
                "component_count": len(graph.components),
                "junction_count": len(graph.junctions),
            }
            result["answer_vector"] = answers
            result["stages"]["question_contract"] = (
                len(paths) == request["route_count"]
                and answers == [False, True, True, True]
                and report.ok
            )
            if result["stages"]["question_contract"]:
                (output / "graphs" / f"{stem}.json").write_text(
                    graph.model_dump_json(indent=2) + "\n", encoding="utf-8"
                )
                for question_index, question in enumerate(example.family.questions, start=1):
                    (output / "questions" / f"{stem}-q{question_index}.json").write_text(
                        question.model_dump_json(indent=2) + "\n", encoding="utf-8"
                    )
            result["status"] = (
                "graph_and_question_validated"
                if result["stages"]["question_contract"]
                else "contract_mismatch"
            )
            result["rendering"] = (
                "not_run_in_sweep; separately demonstrated by witness_first_route4_v1"
            )
        except (ValueError, AssertionError, KeyError) as error:
            result["status"] = "rejected"
            result["error"] = f"{type(error).__name__}: {error}"
        records.append(result)

    report = {
        "schema_version": "witness-first-replay-v1",
        "description": (
            "Replays the saved failed route-count and equipment-budget requests. "
            "This sweep validates graph construction and executable question contracts; "
            "it does not claim that every record passed rendering. A fully rendered, "
            + "independently checked route-4 example is stored alongside this evidence."
        ),
        "baseline_comparison": {
            "graph_first_route_count_sweep": {"accepted": 0, "requested": 6},
            "graph_first_equipment_budget_sweep": {"accepted": 0, "requested": 4},
            "witness_first_graph_and_question_contract": {
                "accepted": sum(record["stages"]["question_contract"] for record in records),
                "requested": len(records),
            },
            "witness_first_full_render_and_artifact_validation": {
                "matching_specimens": 1,
                "rendered_specimens": 1,
                "full_sweep_rendered": False,
                "evidence_directory": "../witness_first_route4_v1/",
                "matching_request": {
                    "seed": 704,
                    "route_count": 4,
                    "equipment_count": [20, 32],
                },
            },
        },
        "request_count": len(records),
        "graph_question_accepts": sum(record["stages"]["question_contract"] for record in records),
        "records": records,
    }
    (output / "manifest.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/witness_first_sweep_v1"))
    args = parser.parse_args()
    report = run_sweep(args.output)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "requests": report["request_count"],
                "graph_question_accepts": report["graph_question_accepts"],
            },
            sort_keys=True,
        )
    )
    return 0 if report["graph_question_accepts"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

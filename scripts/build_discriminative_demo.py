#!/usr/bin/env python3
"""Build a reproducible graph-derived competing-solver demo suite.

This is a generator-method experiment. It does not contain model predictions
and does not establish that the listed solvers explain any model's behavior.
"""

from __future__ import annotations

import json
import random
import statistics
from pathlib import Path
from typing import Any

from pidfactory.canonical import canonical_hash
from pidfactory.discriminative import (
    DiagnosticTask,
    Hypothesis,
    random_suite_coverage,
    select_discriminative_suite,
)
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    DependencyExpression,
    VariableGate,
    make_dependency_intervention_family,
)
from pidfactory.domain.patterns import build_crossing, build_measurement_control
from pidfactory.domain.schema import ComponentType
from pidfactory.oracle import AnswerType, QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle, oracle_family
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.visual_reconstruction import (
    verify_png_raster_support,
    verify_svg_process_graph,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/discriminative_synthesis_v1"
HYPOTHESES = (
    Hypothesis.CORRECT,
    Hypothesis.DIRECTION_BLIND,
    Hypothesis.REVERSE_DIRECTION,
    Hypothesis.IGNORE_REQUIRED,
    Hypothesis.IGNORE_EXCLUDED,
    Hypothesis.IGNORE_ROUTE_CONSTRAINTS,
    Hypothesis.FIRST_ENUMERATED_ROUTE,
    Hypothesis.CROSSING_AS_JUNCTION,
    Hypothesis.EDGE_TYPE_BLIND,
    Hypothesis.ALWAYS_TRUE,
    Hypothesis.ALWAYS_FALSE,
)


def _expressions() -> tuple[DependencyExpression, ...]:
    a, b, c, d = (VariableGate(name) for name in "ABCD")
    return (
        AllOf((a, b)),
        AnyOf((a, b)),
        AllOf((a, AnyOf((b, c)))),
        AnyOf((a, AllOf((b, c)))),
        AllOf((AnyOf((a, b)), AnyOf((c, d)))),
        AnyOf((AllOf((a, b)), AllOf((c, d)))),
        AllOf((a, AnyOf((b, AllOf((c, d)))))),
    )


def _task_candidates() -> tuple[list[DiagnosticTask], dict[str, QuestionSpec]]:
    tasks: list[DiagnosticTask] = []
    questions: dict[str, QuestionSpec] = {}
    index = 0
    for expression_index, expression in enumerate(_expressions()):
        for seed_offset in range(4):
            family = make_dependency_intervention_family(
                expression, seed=1400 + expression_index * 17 + seed_offset
            )
            for variant in family.variants:
                index += 1
                task_id = f"candidate-{index:04d}"
                question = variant.question
                tasks.append(
                    DiagnosticTask(
                        task_id,
                        variant.graph,
                        question.program,
                        question.arguments,
                    )
                )
                questions[task_id] = question

                # Add a second executable operation on the same graph. It asks
                # whether any route simultaneously includes one equipment item
                # and excludes another; the graph oracle determines the answer.
                internals = sorted(
                    (
                        component
                        for component in variant.graph.components
                        if component.type not in {ComponentType.INLET, ComponentType.OUTLET}
                    ),
                    key=lambda component: component.id,
                )
                if len(internals) >= 2:
                    source_tag = variant.graph.component_map()[
                        str(question.arguments["source_id"])
                    ].tag
                    target_tag = variant.graph.component_map()[
                        str(question.arguments["target_id"])
                    ].tag
                    constrained_args: dict[str, Any] = {
                        "source_id": question.arguments["source_id"],
                        "target_id": question.arguments["target_id"],
                        "required_ids": [internals[0].id],
                        "excluded_ids": [internals[-1].id],
                    }
                    result = evaluate_oracle(
                        variant.graph, "multi_constraint_route_exists", constrained_args
                    )
                    constrained_question = question.model_copy(
                        update={
                            "prompt": (
                                f"Is there a directed process-piping route from "
                                f"{source_tag} to {target_tag} that passes through "
                                f"{internals[0].tag} and avoids {internals[-1].tag}?"
                            ),
                            "answer": result.answer,
                            "answer_type": result.answer_type,
                            "accepted_answers": (result.answer,),
                            "solution": "The answer follows from the graph's directed process routes.",
                            "program": "multi_constraint_route_exists",
                            "family": oracle_family("multi_constraint_route_exists"),
                            "arguments": constrained_args,
                            "component_ids": result.component_ids,
                            "edge_ids": result.edge_ids,
                        }
                    )
                    index += 1
                    constrained_id = f"candidate-{index:04d}"
                    tasks.append(
                        DiagnosticTask(
                            constrained_id,
                            variant.graph,
                            constrained_question.program,
                            constrained_question.arguments,
                        )
                    )
                    questions[constrained_id] = constrained_question

    crossing_graph = build_crossing(812, random.Random(812))
    crossing_source = next(item for item in crossing_graph.components if item.tag == "IN-812")
    crossing_target = next(item for item in crossing_graph.components if item.tag == "OUT-824")
    crossing_arguments: dict[str, object] = {
        "source_id": crossing_source.id,
        "target_id": crossing_target.id,
        "required_ids": [],
        "excluded_ids": [],
    }
    crossing_result = evaluate_oracle(
        crossing_graph, "count_constrained_process_routes", crossing_arguments
    )
    crossing_family = oracle_family("count_constrained_process_routes")
    assert crossing_family is not None
    crossing_question = QuestionSpec(
        family=crossing_family,
        prompt=(
            "How many directed process-piping routes connect IN-812 to OUT-824? "
            "Treat only marked junctions as connected."
        ),
        answer=crossing_result.answer,
        answer_type=AnswerType.INTEGER,
        accepted_answers=(crossing_result.answer,),
        solution="The two depicted routes cross without a connected junction.",
        program="count_constrained_process_routes",
        arguments=crossing_arguments,
        component_ids=(crossing_source.id, crossing_target.id),
        difficulty={"hops": 2, "relevant_branches": 0, "crossings": 1},
    )
    crossing_task_id = "candidate-crossing-as-junction"
    tasks.append(
        DiagnosticTask(
            crossing_task_id,
            crossing_graph,
            crossing_question.program,
            crossing_question.arguments,
            graph_family_id=crossing_graph.id,
        )
    )
    questions[crossing_task_id] = crossing_question

    instrumentation_graph = build_measurement_control(900, random.Random(900))
    instrumentation_source = next(
        item for item in instrumentation_graph.components if item.tag == "PIC-905"
    )
    instrumentation_target = next(
        item for item in instrumentation_graph.components if item.tag == "OUT-903"
    )
    instrumentation_arguments: dict[str, object] = {
        "source_id": instrumentation_source.id,
        "target_id": instrumentation_target.id,
        "required_ids": [],
        "excluded_ids": [],
    }
    instrumentation_result = evaluate_oracle(
        instrumentation_graph,
        "count_constrained_process_routes",
        instrumentation_arguments,
    )
    instrumentation_family = oracle_family("count_constrained_process_routes")
    assert instrumentation_family is not None
    instrumentation_question = QuestionSpec(
        family=instrumentation_family,
        prompt=(
            "How many directed process-piping routes connect PIC-905 to OUT-903? "
            "Measurement and control signal lines are not process pipes."
        ),
        answer=instrumentation_result.answer,
        answer_type=AnswerType.INTEGER,
        accepted_answers=(instrumentation_result.answer,),
        solution=(
            "The controller connects by a control signal; no process-piping route starts there."
        ),
        program="count_constrained_process_routes",
        arguments=instrumentation_arguments,
        component_ids=(instrumentation_source.id, instrumentation_target.id),
        difficulty={"hops": 2, "relevant_branches": 0, "crossings": 0},
    )
    instrumentation_task_id = "candidate-signal-as-process"
    tasks.append(
        DiagnosticTask(
            instrumentation_task_id,
            instrumentation_graph,
            instrumentation_question.program,
            instrumentation_question.arguments,
            graph_family_id=instrumentation_graph.id,
        )
    )
    questions[instrumentation_task_id] = instrumentation_question
    return tasks, questions


def _plain(value: Any) -> Any:
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    candidates, questions = _task_candidates()
    suite = select_discriminative_suite(
        candidates,
        hypotheses=HYPOTHESES,
        budget=12,
        max_per_graph_family=1,
    )
    random_scores = [
        random_suite_coverage(
            suite,
            budget=12,
            seed=900_000 + seed,
            max_per_graph_family=1,
        )
        for seed in range(1000)
    ]
    candidate_by_id = {task.task_id: task for task in candidates}
    selected_records: list[dict[str, Any]] = []
    cards: list[str] = []
    for number, task_id in enumerate(suite.selected_task_ids, start=1):
        task = candidate_by_id[task_id]
        question = questions[task_id]
        artifacts = render_graph(
            task.graph,
            svg_width=1800,
            svg_height=1200,
            font_size=20,
            png_width=2400,
            png_height=1600,
        )
        reports = validate_artifacts(
            artifacts,
            question,
            png_width=2400,
            png_height=1600,
            font_size=20,
            svg_ref=f"selected/{number:02d}.svg",
        )
        failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
        if failed:
            raise RuntimeError(f"selected candidate {task_id} failed artifact validation: {failed}")
        visual_audit = verify_svg_process_graph(task.graph, artifacts.svg_text, question)
        if (
            not visual_audit.reconstruction.complete
            or not visual_audit.graph_relationships_match
            or visual_audit.answer_matches is not True
        ):
            raise RuntimeError(
                f"selected candidate {task_id} failed independent SVG reconstruction: "
                f"{visual_audit.issues}"
            )
        raster_audit = verify_png_raster_support(artifacts.svg_text, artifacts.png_bytes)
        if not raster_audit.supported:
            raise RuntimeError(
                f"selected candidate {task_id} failed PNG raster corroboration: "
                f"{raster_audit.issues}"
            )
        stem = f"task-{number:02d}"
        (OUTPUT / f"{stem}.png").write_bytes(artifacts.png_bytes)
        (OUTPUT / f"{stem}.svg").write_text(artifacts.svg_text, encoding="utf-8")
        (OUTPUT / f"{stem}.graph.json").write_text(
            json.dumps(task.graph.model_dump(mode="json"), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        predictions = suite.candidate_signatures[
            next(i for i, item in enumerate(suite.candidate_signatures) if item.task_id == task_id)
        ].predictions
        record = {
            "task_id": task_id,
            "program": task.program,
            "question": question.prompt,
            "reference_answer": task.correct_answer,
            "graph_hash": canonical_hash(task.graph.canonical_dict()),
            "component_count": len(task.graph.components),
            "connection_count": len(task.graph.connections),
            "predictions": {
                hypothesis.value: {
                    "applicable": prediction.applicable,
                    "answer": prediction.answer,
                    "rationale": prediction.rationale,
                }
                for hypothesis, prediction in predictions.items()
            },
            "validation": {name: report.to_dict() for name, report in reports.items()},
            "independent_svg_reconstruction": {
                "complete": visual_audit.reconstruction.complete,
                "graph_relationships_match": visual_audit.graph_relationships_match,
                "recomputed_answer": visual_audit.recomputed_answer,
                "answer_matches": visual_audit.answer_matches,
                "reconstructed_node_count": len(visual_audit.reconstruction.nodes),
                "reconstructed_process_edge_count": len(visual_audit.reconstruction.process_edges),
                "issues": list(visual_audit.issues),
                "evidence": list(visual_audit.reconstruction.evidence),
                "png_raster": {
                    "image_size": list(raster_audit.image_size),
                    "pipe_sample_count": raster_audit.pipe_sample_count,
                    "pipe_sample_support": raster_audit.pipe_sample_support,
                    "pipe_line_support": list(raster_audit.pipe_line_support),
                    "arrow_ink_counts": list(raster_audit.arrow_ink_counts),
                    "issues": list(raster_audit.issues),
                },
            },
            "image": f"{stem}.png",
            "svg": f"{stem}.svg",
            "graph": f"{stem}.graph.json",
        }
        selected_records.append(record)
        cards.append(
            f"<article><h2>{number}. {question.program}</h2><p>{question.prompt}</p>"
            f"<a href='{stem}.png'><img src='{stem}.png' alt='Generated P&amp;ID task {number}'></a>"
            f"<details><summary>Internal oracle and solver predictions</summary>"
            f"<pre>{json.dumps(record['predictions'], indent=2)}</pre></details></article>"
        )

    report = {
        "experiment": "PIDFactory discriminative candidate selection v1",
        "status": "synthetic solver-method validation; no model predictions",
        "hypotheses": [item.value for item in HYPOTHESES],
        "candidate_count": len(candidates),
        "generated_intervention_families": len(_expressions()) * 4,
        "unique_selected_graph_families": len(
            {candidate_by_id[task_id].group_id for task_id in suite.selected_task_ids}
        ),
        "requested_max_budget": 12,
        "selected_task_count": len(suite.selected_task_ids),
        "selection_graph_family_cap": 1,
        "random_sampling_graph_family_cap": 1,
        "hypothesis_pairs_distinguishable_in_pool": len(suite.distinguishable_pairs),
        "targeted_pairs_covered": len(suite.covered_pairs),
        "targeted_pair_coverage": suite.pair_coverage,
        "random_1000_draw_mean": statistics.mean(random_scores),
        "random_1000_draw_stdev": statistics.pstdev(random_scores),
        "random_1000_draw_min": min(random_scores),
        "random_1000_draw_max": max(random_scores),
        "random_1000_draw_ge_targeted": sum(
            score >= suite.pair_coverage for score in random_scores
        ),
        "covered_hypothesis_pairs": [list(pair) for pair in suite.covered_pairs],
        "distinguishable_hypothesis_pairs": [list(pair) for pair in suite.distinguishable_pairs],
        "selected_tasks": selected_records,
    }
    (OUTPUT / "report.json").write_text(
        json.dumps(_plain(report), indent=2, sort_keys=True), encoding="utf-8"
    )
    (OUTPUT / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>PIDFactory discriminative synthesis v1</title>"
        "<style>body{font:16px system-ui;max-width:1200px;margin:2rem auto;padding:0 1rem}"
        "article{border-top:1px solid #aaa;padding:1rem 0}img{max-width:100%;height:auto}"
        "pre{overflow:auto;background:#eee;padding:1rem}</style>"
        "<h1>Discriminative candidate suite</h1><p>Internal development evidence. "
        "Synthetic solver predictions only; no model results.</p>"
        f"<p>Selected pair coverage: {len(suite.covered_pairs)}/{len(suite.distinguishable_pairs)}. "
        f"Random selection mean: {statistics.mean(random_scores):.3f}.</p>" + "\n".join(cards),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "output": str(OUTPUT),
                "candidate_count": len(candidates),
                "selected": list(suite.selected_task_ids),
                "targeted_coverage": suite.pair_coverage,
                "random_mean": statistics.mean(random_scores),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

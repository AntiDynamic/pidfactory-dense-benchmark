"""Compare targeted task selection with random sampling on generated graph families.

This measures coverage of explicitly implemented alternative solvers. It is not
an evaluation of a vision-language model or a claim about model reasoning.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean
from typing import Any

from pidfactory.advanced_synthesis import synthesize_interacting_route_constraints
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
from pidfactory.domain.schema import DiagramGraph


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _expressions() -> tuple[tuple[str, DependencyExpression], ...]:
    a, b, c, d = (VariableGate(name) for name in "ABCD")
    return (
        ("A_and_B_or_C", AllOf((a, AnyOf((b, c))))),
        ("A_or_B_and_C", AnyOf((a, AllOf((b, c))))),
        ("A_or_B_and_C_or_D", AllOf((AnyOf((a, b)), AnyOf((c, d))))),
        ("A_and_B_or_C_and_D", AnyOf((AllOf((a, b)), AllOf((c, d))))),
        ("A_and_B_or_C_and_D_nested", AllOf((a, AnyOf((b, AllOf((c, d))))))),
    )


def build_candidate_tasks(seed_count: int, advanced_graph_dir: Path) -> list[DiagnosticTask]:
    """Create independent graph-family candidates from five compositions."""
    if seed_count < 1:
        raise ValueError("seed_count must be positive")
    candidates: list[DiagnosticTask] = []
    for expression_name, expression in _expressions():
        for seed in range(seed_count):
            family = make_dependency_intervention_family(expression, seed=1000 + seed)
            family_id = "f-" + _digest(f"{expression_name}:{seed}")
            for variant in family.variants:
                state = "".join("1" if value else "0" for value in variant.state)
                task_id = "t-" + _digest(f"{family_id}:{state}")
                candidates.append(
                    DiagnosticTask(
                        task_id=task_id,
                        graph=variant.graph,
                        program=variant.question.program,
                        arguments=variant.question.arguments,
                        graph_family_id=family_id,
                    )
                )
    for graph_path in sorted(advanced_graph_dir.glob("network-*.json")):
        graph = DiagramGraph.model_validate_json(graph_path.read_text(encoding="utf-8"))
        graph_family_id = "f-" + _digest(f"advanced:{graph_path.stem}")
        constraint_family = synthesize_interacting_route_constraints(graph)
        for question_index, question in enumerate(constraint_family.questions):
            task_id = "t-" + _digest(f"{graph_family_id}:q{question_index}")
            candidates.append(
                DiagnosticTask(
                    task_id=task_id,
                    graph=graph,
                    program=question.program,
                    arguments=question.arguments,
                    graph_family_id=graph_family_id,
                )
            )
    return candidates


def run_study(
    *, seed_count: int = 8, repetitions: int = 200, advanced_graph_dir: Path
) -> dict[str, Any]:
    if repetitions < 1:
        raise ValueError("repetitions must be positive")
    hypotheses = (
        Hypothesis.CORRECT,
        Hypothesis.DIRECTION_BLIND,
        Hypothesis.REVERSE_DIRECTION,
        Hypothesis.FIRST_ENUMERATED_ROUTE,
        Hypothesis.ALWAYS_TRUE,
        Hypothesis.ALWAYS_FALSE,
    )
    candidates = build_candidate_tasks(seed_count, advanced_graph_dir)
    family_count = seed_count * len(_expressions()) + len(
        tuple(advanced_graph_dir.glob("network-*.json"))
    )
    budgets = tuple(size for size in (4, 8, 12, 16) if size <= family_count)
    results: list[dict[str, Any]] = []
    for budget in budgets:
        selection = select_discriminative_suite(
            candidates,
            hypotheses=hypotheses,
            budget=budget,
            max_per_graph_family=1,
        )
        random_coverages = [
            random_suite_coverage(
                selection,
                budget=budget,
                seed=replicate,
                max_per_graph_family=1,
            )
            for replicate in range(repetitions)
        ]
        results.append(
            {
                "budget": budget,
                "targeted_pair_coverage": selection.pair_coverage,
                "targeted_selected_task_ids": list(selection.selected_task_ids),
                "targeted_covered_hypothesis_pairs": [
                    list(pair) for pair in selection.covered_pairs
                ],
                "random_pair_coverage_mean": mean(random_coverages),
                "random_pair_coverage_min": min(random_coverages),
                "random_pair_coverage_max": max(random_coverages),
                "random_repetitions": repetitions,
            }
        )

    signatures = select_discriminative_suite(
        candidates,
        hypotheses=hypotheses,
        budget=0,
        max_per_graph_family=1,
    )
    return {
        "schema_version": "discriminative_selection_study_v1",
        "study_type": "generated-graph alternative-solver coverage; no model inference",
        "candidate_graph_families": family_count,
        "candidate_tasks": len(candidates),
        "advanced_composition_graphs": len(tuple(advanced_graph_dir.glob("network-*.json"))),
        "candidate_expression_classes": [name for name, _ in _expressions()],
        "hypotheses": [hypothesis.value for hypothesis in hypotheses],
        "distinguishable_hypothesis_pairs": [
            list(pair) for pair in signatures.distinguishable_pairs
        ],
        "pair_universe_size": len(signatures.distinguishable_pairs),
        "family_cap_per_selection": 1,
        "results": results,
        "interpretation_limits": [
            "The alternative solvers are explicit deterministic strategies, not an exhaustive model of errors.",
            "Coverage measures solver-pair disagreement on graph-oracle-backed candidates only.",
            "No images were rendered and no model or human predictions were collected.",
            "Random comparison uses repeated uniform sampling over candidate tasks with the same graph-family cap.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed-count", type=int, default=8)
    parser.add_argument("--repetitions", type=int, default=200)
    parser.add_argument(
        "--advanced-graph-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "docs/evidence/advanced_composition_v1/graphs",
    )
    args = parser.parse_args()
    report = run_study(
        seed_count=args.seed_count,
        repetitions=args.repetitions,
        advanced_graph_dir=args.advanced_graph_dir,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote alternative-solver selection report to {args.out}")


if __name__ == "__main__":
    main()

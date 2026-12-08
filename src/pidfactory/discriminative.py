"""Executable competing solvers and task selection for diagnostic experiments.

This module describes observable alternative strategies. A match is not a
claim about a model's internal reasoning. The initial registry deliberately
supports process-route questions only; visual hypotheses that require rendered
geometry (for example proximity or crossing interpretation) are not applicable
until a visual reconstruction is available.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from random import Random
from typing import Any

from pidfactory.domain.schema import DiagramGraph, EdgeKind
from pidfactory.layout.routing import build_geometry
from pidfactory.oracle_registry import evaluate_oracle

Scalar = bool | int | str


class Hypothesis(StrEnum):
    """Versioned deterministic response strategies supported by v1."""

    CORRECT = "correct_semantic_solver_v1"
    DIRECTION_BLIND = "direction_blind_v1"
    REVERSE_DIRECTION = "reverse_direction_v1"
    IGNORE_REQUIRED = "ignore_required_entities_v1"
    IGNORE_EXCLUDED = "ignore_excluded_entities_v1"
    IGNORE_ROUTE_CONSTRAINTS = "ignore_route_constraints_v1"
    FIRST_ENUMERATED_ROUTE = "first_enumerated_route_v1"
    CROSSING_AS_JUNCTION = "crossing_as_junction_v1"
    EDGE_TYPE_BLIND = "edge_type_blind_v1"
    ALWAYS_TRUE = "constant_true_v1"
    ALWAYS_FALSE = "constant_false_v1"


@dataclass(frozen=True)
class DiagnosticTask:
    """An oracle-backed candidate, bound to its actual semantic graph."""

    task_id: str
    graph: DiagramGraph
    program: str
    arguments: Mapping[str, Any]
    graph_family_id: str | None = None

    def __post_init__(self) -> None:
        if not self.task_id:
            raise ValueError("task_id must not be empty")
        if not self.program:
            raise ValueError("program must not be empty")
        if not isinstance(self.arguments, Mapping):
            raise ValueError("arguments must be a mapping")

    @property
    def correct_answer(self) -> Scalar:
        """Return an independently executed oracle answer, never caller data."""
        return evaluate_oracle(self.graph, self.program, dict(self.arguments)).answer

    @property
    def group_id(self) -> str:
        """Independent semantic-family grouping key for sample selection."""
        return self.graph_family_id or self.graph.id


@dataclass(frozen=True)
class SolverPrediction:
    """One alternative solver's applicability and normalized prediction."""

    hypothesis: Hypothesis
    applicable: bool
    answer: Scalar | None
    rationale: str

    def __post_init__(self) -> None:
        if self.applicable != (self.answer is not None):
            raise ValueError("applicable predictions need an answer; N/A predictions must not")


@dataclass(frozen=True)
class SolverDefinition:
    """Registry entry for one deterministic, explicitly bounded strategy."""

    hypothesis: Hypothesis
    description: str
    applicable: Callable[[DiagnosticTask], bool]
    solve: Callable[[DiagnosticTask], Scalar]


@dataclass(frozen=True)
class CandidateSignature:
    task_id: str
    group_id: str
    correct_answer: Scalar
    predictions: Mapping[Hypothesis, SolverPrediction]


@dataclass(frozen=True)
class SuiteSelection:
    selected_task_ids: tuple[str, ...]
    candidate_signatures: tuple[CandidateSignature, ...]
    distinguishable_pairs: tuple[tuple[str, str], ...]
    covered_pairs: tuple[tuple[str, str], ...]
    pair_coverage: float


_ROUTE_PROGRAMS = frozenset(
    {
        "reachable_process",
        "exists_path_avoiding",
        "reachable_requiring_avoiding",
        "multi_constraint_route_exists",
        "count_constrained_process_routes",
        "component_on_every_process_route",
    }
)
_BOOLEAN_PROGRAMS = _ROUTE_PROGRAMS - {"count_constrained_process_routes"}


def _route_adjacency(
    graph: DiagramGraph,
    *,
    mode: str,
    crossing_confusion: bool = False,
    edge_type_blind: bool = False,
) -> dict[str, tuple[str, ...]]:
    """Build a process-only projection under a declared direction mistake."""
    if mode not in {"directed", "undirected", "reversed"}:
        raise ValueError(f"unsupported route projection: {mode}")
    adjacency: dict[str, set[str]] = {}
    for component in graph.components:
        adjacency.setdefault(component.id, set())
    for junction in graph.junctions:
        adjacency.setdefault(junction.id, set())
    for edge in graph.connections:
        if edge.kind is not EdgeKind.PROCESS_PIPE and not edge_type_blind:
            continue
        source = graph.endpoint_owner_id(edge.source)
        target = graph.endpoint_owner_id(edge.target)
        if mode == "directed":
            adjacency.setdefault(source, set()).add(target)
        elif mode == "reversed":
            adjacency.setdefault(target, set()).add(source)
        else:
            adjacency.setdefault(source, set()).add(target)
            adjacency.setdefault(target, set()).add(source)
    if crossing_confusion:
        declared_raw = graph.metadata.get("crossing_ids", [])
        declared = (
            {value for value in declared_raw if isinstance(value, str)}
            if isinstance(declared_raw, list)
            else set()
        )
        if declared:
            geometry = build_geometry(graph, svg_width=1200, svg_height=800, font_size=18)
            connections = graph.connection_map()
            for crossing in geometry.crossings:
                if crossing.id not in declared or len(crossing.edge_ids) != 2:
                    continue
                first, second = (connections.get(edge_id) for edge_id in crossing.edge_ids)
                if (
                    first is None
                    or second is None
                    or first.kind is not EdgeKind.PROCESS_PIPE
                    or second.kind is not EdgeKind.PROCESS_PIPE
                ):
                    continue
                first_source = graph.endpoint_owner_id(first.source)
                first_target = graph.endpoint_owner_id(first.target)
                second_source = graph.endpoint_owner_id(second.source)
                second_target = graph.endpoint_owner_id(second.target)
                if not first.design_direction:
                    first_source, first_target = first_target, first_source
                if not second.design_direction:
                    second_source, second_target = second_target, second_source
                # A mistaken junction joins incoming ends to the other route's
                # outgoing end, while retaining each original direct connection.
                adjacency.setdefault(first_source, set()).add(second_target)
                adjacency.setdefault(second_source, set()).add(first_target)
    return {node: tuple(sorted(neighbors)) for node, neighbors in adjacency.items()}


def _simple_routes(
    adjacency: Mapping[str, Sequence[str]],
    source: str,
    target: str,
    *,
    limit: int = 4096,
) -> tuple[tuple[str, ...], ...]:
    """Enumerate simple routes exactly within a fail-closed bound."""
    if source not in adjacency or target not in adjacency:
        return ()
    result: list[tuple[str, ...]] = []
    stack: list[tuple[str, tuple[str, ...]]] = [(source, (source,))]
    while stack:
        current, path = stack.pop()
        if current == target:
            result.append(path)
            if len(result) > limit:
                raise ValueError(f"alternative solver route set exceeds bound {limit}")
            continue
        for neighbor in reversed(adjacency.get(current, ())):
            if neighbor not in path:
                stack.append((neighbor, (*path, neighbor)))
    return tuple(result)


def _route_predicate(program: str, arguments: Mapping[str, Any], route: Sequence[str]) -> bool:
    nodes = set(route)
    if program == "reachable_process":
        return True
    if program == "exists_path_avoiding":
        avoid = arguments.get("avoid_id")
        return avoid is None or avoid not in nodes
    if program == "reachable_requiring_avoiding":
        required = arguments.get("required_id")
        avoid = arguments.get("avoid_id")
        return (required is None or required in nodes) and (avoid is None or avoid not in nodes)
    if program in {"multi_constraint_route_exists", "count_constrained_process_routes"}:
        required = set(arguments.get("required_ids", ()))
        excluded = set(arguments.get("excluded_ids", ()))
        return required.issubset(nodes) and not excluded.intersection(nodes)
    if program == "component_on_every_process_route":
        return arguments["component_id"] in nodes
    raise ValueError(f"unsupported route program: {program}")


def _alternative_route_answer(
    task: DiagnosticTask,
    *,
    mode: str,
    ignored: str | None = None,
    first_only: bool = False,
    crossing_confusion: bool = False,
    edge_type_blind: bool = False,
) -> Scalar:
    if task.program not in _ROUTE_PROGRAMS:
        raise NotImplementedError("hypothesis is not applicable to this question program")
    args = dict(task.arguments)
    routes = _simple_routes(
        _route_adjacency(
            task.graph,
            mode=mode,
            crossing_confusion=crossing_confusion,
            edge_type_blind=edge_type_blind,
        ),
        str(args["source_id"]),
        str(args["target_id"]),
    )
    if ignored == "required":
        args.pop("required_id", None)
        args["required_ids"] = []
    elif ignored == "excluded":
        args.pop("avoid_id", None)
        args["excluded_ids"] = []
    elif ignored == "constraints":
        args.pop("required_id", None)
        args.pop("avoid_id", None)
        args["required_ids"] = []
        args["excluded_ids"] = []

    if first_only:
        routes = routes[:1]
    accepted = [route for route in routes if _route_predicate(task.program, args, route)]
    if task.program == "count_constrained_process_routes":
        return len(accepted)
    if task.program == "component_on_every_process_route":
        # Oracle questions require at least one route; preserve the same
        # convention rather than vacuously treating an empty set as true.
        if not routes:
            raise ValueError("all-route question has no candidate route")
        return len(accepted) == len(routes)
    return bool(accepted)


def _route_solver(
    *,
    mode: str = "directed",
    ignored: str | None = None,
    first_only: bool = False,
    crossing_confusion: bool = False,
    edge_type_blind: bool = False,
) -> Callable[[DiagnosticTask], Scalar]:
    return lambda task: _alternative_route_answer(
        task,
        mode=mode,
        ignored=ignored,
        first_only=first_only,
        crossing_confusion=crossing_confusion,
        edge_type_blind=edge_type_blind,
    )


def _has_declared_crossing(task: DiagnosticTask) -> bool:
    raw = task.graph.metadata.get("crossing_ids", [])
    return task.program in _ROUTE_PROGRAMS and isinstance(raw, list) and bool(raw)


def _boolean_task(task: DiagnosticTask) -> bool:
    return task.program in _BOOLEAN_PROGRAMS and isinstance(task.correct_answer, bool)


def _supports_route_task(task: DiagnosticTask) -> bool:
    return task.program in _ROUTE_PROGRAMS


def _constant(answer: bool) -> Callable[[DiagnosticTask], Scalar]:
    return lambda _task: answer


HYPOTHESIS_REGISTRY: dict[Hypothesis, SolverDefinition] = {
    Hypothesis.CORRECT: SolverDefinition(
        Hypothesis.CORRECT,
        "typed executable reference oracle",
        lambda _task: True,
        lambda task: task.correct_answer,
    ),
    Hypothesis.DIRECTION_BLIND: SolverDefinition(
        Hypothesis.DIRECTION_BLIND,
        "treat process edges as undirected",
        _supports_route_task,
        _route_solver(mode="undirected"),
    ),
    Hypothesis.REVERSE_DIRECTION: SolverDefinition(
        Hypothesis.REVERSE_DIRECTION,
        "reverse every process edge",
        _supports_route_task,
        _route_solver(mode="reversed"),
    ),
    Hypothesis.IGNORE_REQUIRED: SolverDefinition(
        Hypothesis.IGNORE_REQUIRED,
        "drop required-entity predicates",
        _supports_route_task,
        _route_solver(ignored="required"),
    ),
    Hypothesis.IGNORE_EXCLUDED: SolverDefinition(
        Hypothesis.IGNORE_EXCLUDED,
        "drop excluded-entity predicates",
        _supports_route_task,
        _route_solver(ignored="excluded"),
    ),
    Hypothesis.IGNORE_ROUTE_CONSTRAINTS: SolverDefinition(
        Hypothesis.IGNORE_ROUTE_CONSTRAINTS,
        "drop all route entity constraints",
        _supports_route_task,
        _route_solver(ignored="constraints"),
    ),
    Hypothesis.FIRST_ENUMERATED_ROUTE: SolverDefinition(
        Hypothesis.FIRST_ENUMERATED_ROUTE,
        "evaluate only the first ID-ordered route",
        _supports_route_task,
        _route_solver(first_only=True),
    ),
    Hypothesis.CROSSING_AS_JUNCTION: SolverDefinition(
        Hypothesis.CROSSING_AS_JUNCTION,
        "treat each declared unconnected process crossing as a junction",
        _has_declared_crossing,
        _route_solver(crossing_confusion=True),
    ),
    Hypothesis.EDGE_TYPE_BLIND: SolverDefinition(
        Hypothesis.EDGE_TYPE_BLIND,
        "treat measurement and control connections as process pipes",
        _supports_route_task,
        _route_solver(edge_type_blind=True),
    ),
    Hypothesis.ALWAYS_TRUE: SolverDefinition(
        Hypothesis.ALWAYS_TRUE,
        "constant YES for Boolean operations",
        _boolean_task,
        _constant(True),
    ),
    Hypothesis.ALWAYS_FALSE: SolverDefinition(
        Hypothesis.ALWAYS_FALSE,
        "constant NO for Boolean operations",
        _boolean_task,
        _constant(False),
    ),
}


def predict(task: DiagnosticTask, hypothesis: Hypothesis) -> SolverPrediction:
    """Run one registered competing strategy on a candidate task."""
    definition = HYPOTHESIS_REGISTRY.get(hypothesis)
    if definition is None:
        return SolverPrediction(hypothesis, False, None, "strategy is not registered")
    if not definition.applicable(task):
        return SolverPrediction(hypothesis, False, None, definition.description)
    try:
        answer = definition.solve(task)
    except (KeyError, ValueError, NotImplementedError) as error:
        return SolverPrediction(hypothesis, False, None, f"not applicable: {error}")
    return SolverPrediction(hypothesis, True, answer, definition.description)


def signature(task: DiagnosticTask, hypotheses: Sequence[Hypothesis]) -> CandidateSignature:
    """Evaluate every requested alternative and verify the declared answer."""
    predictions = {hypothesis: predict(task, hypothesis) for hypothesis in hypotheses}
    correct = predictions.get(Hypothesis.CORRECT)
    if correct is not None and correct.answer != task.correct_answer:
        raise ValueError("correct solver prediction differs from executable oracle")
    return CandidateSignature(task.task_id, task.group_id, task.correct_answer, predictions)


def _pair_key(first: Hypothesis, second: Hypothesis) -> tuple[str, str]:
    return tuple(sorted((first.value, second.value)))  # type: ignore[return-value]


def _distinguishable_pairs(
    signatures: Sequence[CandidateSignature],
) -> tuple[tuple[str, str], ...]:
    pairs: set[tuple[str, str]] = set()
    for result in signatures:
        applicable = [
            (hypothesis, prediction.answer)
            for hypothesis, prediction in result.predictions.items()
            if prediction.applicable
        ]
        for (first, first_answer), (second, second_answer) in combinations(applicable, 2):
            if type(first_answer) is not type(second_answer) or first_answer != second_answer:
                pairs.add(_pair_key(first, second))
    return tuple(sorted(pairs))


def select_discriminative_suite(
    candidates: Sequence[DiagnosticTask],
    *,
    hypotheses: Sequence[Hypothesis],
    budget: int,
    max_per_graph_family: int | None = None,
) -> SuiteSelection:
    """Greedily select a deterministic suite maximizing new strategy pairs.

    This is a bounded greedy set-cover heuristic, not a global optimality
    guarantee. Ties are resolved by opaque task ID for reproducibility.
    """
    if budget < 0:
        raise ValueError("budget must be non-negative")
    if max_per_graph_family is not None and max_per_graph_family < 1:
        raise ValueError("max_per_graph_family must be positive when specified")
    if len({task.task_id for task in candidates}) != len(candidates):
        raise ValueError("candidate task IDs must be unique")
    if len(set(hypotheses)) != len(hypotheses):
        raise ValueError("hypotheses must be unique")
    if Hypothesis.CORRECT not in hypotheses:
        raise ValueError("hypothesis list must include the correct semantic solver")
    signatures = tuple(signature(task, hypotheses) for task in candidates)
    universe = _distinguishable_pairs(signatures)
    by_id = {item.task_id: item for item in signatures}
    selected: list[str] = []
    covered: set[tuple[str, str]] = set()
    selected_groups: dict[str, int] = {}
    while len(selected) < min(budget, len(candidates)):
        best: tuple[int, str, set[tuple[str, str]]] | None = None
        for task_id, result in by_id.items():
            if task_id in selected:
                continue
            if (
                max_per_graph_family is not None
                and selected_groups.get(result.group_id, 0) >= max_per_graph_family
            ):
                continue
            new_pairs = set(_distinguishable_pairs((result,))) - covered
            candidate = (len(new_pairs), task_id, new_pairs)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        if best is None or not best[2]:
            break
        _, task_id, new_pairs = best
        selected.append(task_id)
        group_id = by_id[task_id].group_id
        selected_groups[group_id] = selected_groups.get(group_id, 0) + 1
        covered.update(new_pairs)
    return SuiteSelection(
        tuple(selected),
        signatures,
        universe,
        tuple(sorted(covered)),
        len(covered) / len(universe) if universe else 1.0,
    )


def random_suite_coverage(
    selection: SuiteSelection,
    *,
    budget: int,
    seed: int,
    max_per_graph_family: int | None = None,
) -> float:
    """Return reproducible random pair coverage, optionally group-capped."""
    if budget < 0:
        raise ValueError("budget must be non-negative")
    if max_per_graph_family is not None and max_per_graph_family < 1:
        raise ValueError("max_per_graph_family must be positive when specified")
    rng = Random(seed)
    candidates = list(selection.candidate_signatures)
    if max_per_graph_family is None:
        chosen = rng.sample(candidates, min(budget, len(candidates)))
    else:
        rng.shuffle(candidates)
        chosen = []
        group_counts: dict[str, int] = {}
        for candidate in candidates:
            if group_counts.get(candidate.group_id, 0) >= max_per_graph_family:
                continue
            chosen.append(candidate)
            group_counts[candidate.group_id] = group_counts.get(candidate.group_id, 0) + 1
            if len(chosen) >= budget:
                break
    covered = set(_distinguishable_pairs(chosen))
    universe = set(selection.distinguishable_pairs)
    return len(covered) / len(universe) if universe else 1.0


__all__ = [
    "HYPOTHESIS_REGISTRY",
    "CandidateSignature",
    "DiagnosticTask",
    "Hypothesis",
    "SolverDefinition",
    "SolverPrediction",
    "SuiteSelection",
    "predict",
    "random_suite_coverage",
    "select_discriminative_suite",
    "signature",
]

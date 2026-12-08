"""Constructive synthesis for route questions with interacting constraints."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from pidfactory.domain.composition import (
    WitnessFirstSpec,
    synthesize_witness_first_process_network,
)
from pidfactory.domain.graph import enumerate_process_paths_bounded
from pidfactory.domain.schema import ComponentType, DiagramGraph
from pidfactory.oracle import AnswerType, QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle, oracle_family


@dataclass(frozen=True)
class ConstraintRouteFamily:
    """A false multi-constraint question and same-image causal controls."""

    questions: tuple[QuestionSpec, ...]
    certificate: dict[str, Any]

    @property
    def primary(self) -> QuestionSpec:
        return self.questions[0]


@dataclass(frozen=True)
class WitnessFirstExample:
    """A graph and executable question family synthesized from route witnesses."""

    graph: DiagramGraph
    family: ConstraintRouteFamily


def synthesize_interacting_route_constraints(
    graph: DiagramGraph,
    *,
    max_paths: int = 128,
    witness_roles: Mapping[str, str] | None = None,
) -> ConstraintRouteFamily:
    """Find one required component and two separately consequential exclusions.

    The accepted negative case has witness routes for each single-exclusion
    positive control, plus a route that avoids both exclusions but omits the
    required component. Thus neither exclusion alone explains the negative
    answer, and the required predicate also rules out a plausible alternative.
    Search is exact over the bounded simple-route set and fails explicitly.
    """
    sources = [item for item in graph.components if item.type is ComponentType.INLET]
    targets = [item for item in graph.components if item.type is ComponentType.OUTLET]
    if len(sources) != 1 or len(targets) != 1:
        raise ValueError("interacting route synthesis requires exactly one inlet and one outlet")
    source, target = sources[0], targets[0]
    enumeration = enumerate_process_paths_bounded(graph, source.id, target.id, max_paths=max_paths)
    routes = list(enumeration.routes)
    if not routes:
        raise ValueError("interacting route synthesis requires at least one unrestricted route")
    if not enumeration.complete or len(routes) >= max_paths:
        raise ValueError(f"route set reached the enumeration limit ({max_paths})")

    equipment = sorted(
        (
            item
            for item in graph.components
            if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
        ),
        key=lambda item: (item.tag, item.id),
    )
    route_nodes = tuple(frozenset(nodes) for nodes, _ in routes)
    selected: tuple[str, str, str] | None = None
    if witness_roles is not None:
        try:
            selected = (
                witness_roles["witness_required"],
                witness_roles["witness_exclusion_x"],
                witness_roles["witness_exclusion_y"],
            )
        except KeyError as error:
            raise ValueError(f"witness role mapping is missing {error.args[0]}") from error
        if len(set(selected)) != 3 or any(
            item not in {part.id for part in equipment} for item in selected
        ):
            raise ValueError(
                "witness role mapping must name three distinct process equipment nodes"
            )
    else:
        for required in equipment:
            required_routes = [
                index for index, nodes in enumerate(route_nodes) if required.id in nodes
            ]
            if not required_routes:
                continue
            remaining = [item for item in equipment if item.id != required.id]
            for first, second in combinations(remaining, 2):
                excluded = {first.id, second.id}
                if any(
                    required.id in nodes and not excluded.intersection(nodes)
                    for nodes in route_nodes
                ):
                    continue
                violates_first_only = any(
                    required.id in nodes and first.id in nodes and second.id not in nodes
                    for nodes in route_nodes
                )
                violates_second_only = any(
                    required.id in nodes and second.id in nodes and first.id not in nodes
                    for nodes in route_nodes
                )
                avoids_both_without_required = any(
                    required.id not in nodes and not excluded.intersection(nodes)
                    for nodes in route_nodes
                )
                positive_without_first = any(
                    required.id in nodes and second.id not in nodes for nodes in route_nodes
                )
                positive_without_second = any(
                    required.id in nodes and first.id not in nodes for nodes in route_nodes
                )
                if (
                    violates_first_only
                    and violates_second_only
                    and avoids_both_without_required
                    and positive_without_first
                    and positive_without_second
                ):
                    selected = (required.id, first.id, second.id)
                    break
            if selected is not None:
                break
    if selected is None:
        raise ValueError(
            "no route set satisfies the interacting-constraint contract: need distinct "
            "required-route violations for each exclusion, and an exclusion-free route "
            "that omits the required component"
        )

    required_id, first_id, second_id = selected
    tags = {item.id: item.tag for item in graph.components}
    base_arguments: dict[str, object] = {
        "source_id": source.id,
        "target_id": target.id,
        "required_ids": [required_id],
        "excluded_ids": [first_id, second_id],
    }
    specs: list[QuestionSpec] = []
    conditions: tuple[tuple[str, list[str]], ...] = (
        ("both exclusions", [first_id, second_id]),
        ("only the second exclusion", [second_id]),
        ("only the first exclusion", [first_id]),
        ("no exclusions", []),
    )
    family = oracle_family("multi_constraint_route_exists")
    if family is None:
        raise ValueError("multi_constraint_route_exists has no registered question family")
    for _condition, excluded_ids in conditions:
        arguments = {**base_arguments, "excluded_ids": excluded_ids}
        result = evaluate_oracle(graph, "multi_constraint_route_exists", arguments)
        exclusion_clause = (
            f" while avoiding {' and '.join(tags[item] for item in excluded_ids)}"
            if excluded_ids
            else ""
        )
        specs.append(
            QuestionSpec(
                family=family,
                prompt=(
                    f"Does any directed process-piping route from {source.tag} to {target.tag} "
                    f"pass through {tags[required_id]}{exclusion_clause}?"
                ),
                answer=result.answer,
                answer_type=AnswerType.BOOLEAN,
                accepted_answers=(result.answer,),
                solution="Apply every stated component condition to a single directed route.",
                program="multi_constraint_route_exists",
                arguments=arguments,
                component_ids=result.component_ids,
                edge_ids=result.edge_ids,
                difficulty={
                    "relevant_route_count": len(routes),
                    "required_components": 1,
                    "excluded_components": len(excluded_ids),
                    "constraints": 1 + len(excluded_ids),
                    "branching_regions": len(graph.junctions) // 2,
                },
            )
        )

    by_route: list[dict[str, object]] = []
    for nodes, edges in routes:
        node_set = set(nodes)
        reasons = []
        if required_id not in node_set:
            reasons.append("missing_required")
        if first_id in node_set:
            reasons.append("contains_first_exclusion")
        if second_id in node_set:
            reasons.append("contains_second_exclusion")
        by_route.append(
            {
                "equipment_tags": [tags[node] for node in nodes if node in tags],
                "edge_ids": edges,
                "satisfies_primary": not reasons,
                "violations": reasons,
            }
        )
    certificate: dict[str, Any] = {
        "source_tag": source.tag,
        "target_tag": target.tag,
        "required_tags": [tags[required_id]],
        "excluded_tags": [tags[first_id], tags[second_id]],
        "unrestricted_route_count": len(routes),
        "primary_answer": specs[0].answer,
        "single_exclusion_controls": {
            "without_first": specs[1].answer,
            "without_second": specs[2].answer,
        },
        "routes": by_route,
    }
    if specs[0].answer is not False or specs[1].answer is not True or specs[2].answer is not True:
        raise AssertionError("constructed constraint family failed its required answer vector")
    return ConstraintRouteFamily(tuple(specs), certificate)


def synthesize_witness_first_route_family(
    base: int,
    spec: WitnessFirstSpec,
) -> WitnessFirstExample:
    """Construct the route-dependency witness graph, then compile its question."""
    graph = synthesize_witness_first_process_network(base, spec)
    contract = graph.metadata.get("witness_first_contract")
    if not isinstance(contract, dict) or not isinstance(contract.get("role_ids"), dict):
        raise AssertionError("witness-first graph is missing its named semantic roles")
    family = synthesize_interacting_route_constraints(
        graph,
        witness_roles=contract["role_ids"],
    )
    return WitnessFirstExample(graph=graph, family=family)

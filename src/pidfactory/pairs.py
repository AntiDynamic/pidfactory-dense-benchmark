"""Meaning-preserving layout pairs and minimal topology counterfactuals."""

from __future__ import annotations

from dataclasses import dataclass

from pidfactory.config import GeneratorConfig
from pidfactory.domain.complexity import compute_complexity
from pidfactory.domain.graph import (
    process_neighbors,
    process_predecessors,
    reachable,
    reachable_by_enumeration,
)
from pidfactory.domain.schema import DiagramGraph, PatternId, QuestionFamily
from pidfactory.layout.framing import ViewBox
from pidfactory.oracle import AnswerType, QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import RenderArtifacts, prepare_graph_geometry, render_graph
from pidfactory.task_schema import BenchmarkTask, build_task


@dataclass(frozen=True)
class PairResult:
    """A validated variant task plus the artifacts needed to persist it."""

    task: BenchmarkTask
    artifacts: RenderArtifacts
    pair_id: str
    pair_type: str
    changed_edge_ids: tuple[str, ...] = ()


def _rewrite_history(graph: DiagramGraph) -> list[dict[str, object]]:
    raw = graph.metadata.get("rewrite_history", [])
    return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def _render_variant(
    graph: DiagramGraph, config: GeneratorConfig, view_box: ViewBox | None = None
) -> RenderArtifacts:
    return render_graph(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
        profile=config.image_profile,
        debug_overlays=config.debug_overlays,
        view_box=view_box,
    )


def make_layout_variant(
    base: RenderArtifacts,
    spec: QuestionSpec,
    config: GeneratorConfig,
    pair_id: str,
) -> PairResult | None:
    """Re-layout the same graph with a vertical mirror; answer must not change.

    A mirrored drawing that draws a different set of crossings is not a valid
    layout-only counterfactual, so the pair is skipped rather than silently
    changing visual evidence or leaving stale crossing declarations.
    """
    mirrored = base.graph.model_copy(update={"layout_key": "mirror"})
    mirrored, status = prepare_graph_geometry(
        mirrored,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        layout_key="mirror",
    )
    if status != "unchanged":
        return None
    marker_id = spec.arguments.get("marker_id") if spec.program == "marker_has_junction" else None
    if isinstance(marker_id, str):
        declared = mirrored.metadata.get("crossing_ids", [])
        if isinstance(declared, list) and marker_id in declared:
            pass
        elif marker_id not in {junction.id for junction in mirrored.junctions}:
            return None
    # Mirroring can move label extents relative to the base geometry. Reuse the
    # layout, not the old crop: compute a fresh frame from mirrored geometry.
    artifacts = _render_variant(mirrored, config, view_box=None)
    task = build_task(
        graph=mirrored,
        spec=spec,
        geometry=artifacts.geometry,
        image_ref=f"pairs/{mirrored.id}-mirror.png",
        svg_hash=artifacts.svg_hash,
        png_hash=artifacts.png_hash,
        seed=config.seed,
        png_width=config.image_width,
        png_height=config.image_height,
        task_id_suffix="mirror",
        render_profile=config.image_profile,
        pair_id=pair_id,
        pair_type="layout_invariant",
        rewrite_history=_rewrite_history(mirrored),
        complexity=compute_complexity(mirrored, artifacts.geometry).as_dict(),
        view_box=artifacts.view_box,
    )
    return PairResult(
        task=task,
        artifacts=artifacts,
        pair_id=pair_id,
        pair_type="layout_invariant",
    )


COUNTERFACTUAL_PATTERNS = frozenset({PatternId.BYPASS, PatternId.EXCHANGER_BYPASS})


def make_counterfactual_specs(
    graph: DiagramGraph,
) -> tuple[QuestionSpec, QuestionSpec, DiagramGraph, tuple[str, ...]] | None:
    """Build a bypass question and the one-route mutation that flips its answer.

    Exactly one depicted bypass branch (one component plus its two process
    connections) is removed. The main route and all junctions remain unchanged.
    """
    bypass_edges = [
        connection for connection in graph.connections if connection.service == "bypass route"
    ]
    main_edges = [
        connection
        for connection in graph.connections
        if connection.service in {"main route", "exchanger route"}
    ]
    if len(bypass_edges) != 2 or not main_edges:
        return None
    main_candidates = {
        graph.endpoint_owner_id(endpoint)
        for connection in main_edges
        for endpoint in (connection.source, connection.target)
    }
    main_components = [
        owner
        for owner in sorted(main_candidates)
        if owner in graph.component_map()
        and graph.component_map()[owner].type.value not in {"inlet", "outlet"}
    ]
    if len(main_components) != 1:
        return None
    main_owner = main_components[0]
    bypass_owners = {
        graph.endpoint_owner_id(endpoint)
        for connection in bypass_edges
        for endpoint in (connection.source, connection.target)
    }
    bypass_components = {
        owner for owner in bypass_owners if owner in graph.component_map() and owner != main_owner
    }
    if len(bypass_components) != 1:
        return None
    bypass_id = next(iter(bypass_components))
    removed_edges = tuple(sorted(connection.id for connection in bypass_edges))

    process_ids = {
        graph.endpoint_owner_id(endpoint)
        for connection in graph.connections
        if connection.kind.value == "process_pipe"
        for endpoint in (connection.source, connection.target)
    }
    process_components = [
        component for component in graph.components if component.id in process_ids
    ]
    sources = sorted(
        (
            component
            for component in process_components
            if not process_predecessors(graph, component.id)
        ),
        key=lambda item: item.id,
    )
    sinks = sorted(
        (
            component
            for component in process_components
            if not process_neighbors(graph, component.id)
        ),
        key=lambda item: item.id,
    )
    if not sources or not sinks:
        return None
    source, target = sources[0], sinks[0]
    main_tag = graph.component_map()[main_owner].tag
    prompt = (
        f"Is there a depicted process-piping route from {source.tag} to {target.tag} "
        f"that does not pass through {main_tag}?"
    )

    before = reachable(graph, source.id, target.id, avoid={main_owner})
    if not before or before != reachable_by_enumeration(
        graph, source.id, target.id, avoid={main_owner}
    ):
        return None

    mutated = graph.model_copy(
        update={
            "components": tuple(
                component for component in graph.components if component.id != bypass_id
            ),
            "connections": tuple(
                connection for connection in graph.connections if connection.id not in removed_edges
            ),
            "assumptions": (
                *graph.assumptions,
                "Counterfactual: the depicted bypass branch was removed; "
                "only the main route remains.",
            ),
        }
    ).with_computed_occupancy()
    after = reachable(mutated, source.id, target.id, avoid={main_owner})
    if after == before or after != reachable_by_enumeration(
        mutated, source.id, target.id, avoid={main_owner}
    ):
        return None

    def spec_for(value: bool) -> QuestionSpec:
        return QuestionSpec(
            family=QuestionFamily.BYPASS,
            prompt=prompt,
            answer=value,
            answer_type=AnswerType.BOOLEAN,
            accepted_answers=(value,),
            solution=(
                f"Avoiding {main_tag}, a depicted process route "
                f"{'still exists' if value else 'does not exist'} between {source.tag} "
                f"and {target.tag}. This concerns drawn routes only, not valve states."
            ),
            program="exists_path_avoiding",
            arguments={
                "source_id": source.id,
                "target_id": target.id,
                "avoid_id": main_owner,
            },
            component_ids=(source.id, target.id, main_owner),
            edge_ids=(main_edges[0].id,),
            difficulty={"hops": 3, "relevant_branches": 1, "crossings": 0},
        )

    return spec_for(before), spec_for(after), mutated, removed_edges


def make_edge_removal_counterfactual_specs(
    graph: DiagramGraph,
    *,
    edge_id: str,
    source_id: str,
    target_id: str,
    avoid_id: str | None = None,
) -> tuple[QuestionSpec, QuestionSpec, DiagramGraph] | None:
    """Create a reachability pair made pivotal by removing one process edge.

    The same visible question is answered against the original and mutated
    graphs. A result is returned only for a true-to-false answer change, which
    makes non-pivotal edge removals explicit skips. Source, target, and optional
    avoided node may be either components or explicit junctions.
    """
    connection = next((item for item in graph.connections if item.id == edge_id), None)
    if connection is None:
        raise ValueError(f"unknown edge_id: {edge_id}")
    if connection.kind.value != "process_pipe":
        raise ValueError("edge-removal reachability interventions require a process pipe")

    graph_nodes = set(graph.component_map()) | set(graph.junction_map())
    requested_nodes = (source_id, target_id, *((avoid_id,) if avoid_id else ()))
    if any(node_id not in graph_nodes for node_id in requested_nodes):
        raise ValueError("source, target, and avoid IDs must resolve to graph nodes")
    if source_id == target_id or (avoid_id is not None and avoid_id in {source_id, target_id}):
        raise ValueError("source, target, and avoided node must be distinct")

    arguments: dict[str, object] = {"source_id": source_id, "target_id": target_id}
    if avoid_id is not None:
        arguments["avoid_id"] = avoid_id
        program = "exists_path_avoiding"
        family = QuestionFamily.BYPASS
    else:
        program = "reachable_process"
        family = QuestionFamily.PATH

    original_result = evaluate_oracle(graph, program, arguments)
    mutated_graph = graph.model_copy(
        update={
            "connections": tuple(item for item in graph.connections if item.id != edge_id),
            "assumptions": (
                *graph.assumptions,
                f"Counterfactual: depicted process-pipe connection {edge_id} is absent.",
            ),
        }
    ).with_computed_occupancy()
    mutated_result = evaluate_oracle(mutated_graph, program, arguments)
    if original_result.answer is not True or mutated_result.answer is not False:
        return None

    def node_tag(node_id: str) -> str:
        component = graph.component_map().get(node_id)
        if component is not None:
            return component.tag
        junction = graph.junction_map().get(node_id)
        if junction is not None:
            return junction.tag
        raise ValueError(f"unknown graph node: {node_id}")

    prompt = (
        f"Is there a depicted process-piping route from {node_tag(source_id)} to "
        f"{node_tag(target_id)}"
        + (f" that avoids {node_tag(avoid_id)}?" if avoid_id is not None else "?")
    )
    evidence_nodes = tuple(dict.fromkeys(requested_nodes))

    def spec_for(answer: bool, *, present: bool) -> QuestionSpec:
        return QuestionSpec(
            family=family,
            prompt=prompt,
            answer=answer,
            answer_type=AnswerType.BOOLEAN,
            accepted_answers=(answer,),
            solution=(
                "A depicted directed process route "
                f"{'exists' if answer else 'does not exist'} under the stated node constraint."
            ),
            program=program,
            arguments=arguments,
            component_ids=evidence_nodes,
            edge_ids=(edge_id,) if present else (),
            difficulty={"hops": 1, "relevant_branches": 1, "counterfactual_edges": 1},
        )

    return (
        spec_for(True, present=True),
        spec_for(False, present=False),
        mutated_graph,
    )


def make_counterfactual_variant(
    mutated_graph: DiagramGraph,
    variant_spec: QuestionSpec,
    config: GeneratorConfig,
    pair_id: str,
    changed_edge_ids: tuple[str, ...],
    view_box: ViewBox | None = None,
) -> PairResult:
    """Render and package the topology-changed variant of a bypass task."""
    mutated_graph, _ = prepare_graph_geometry(
        mutated_graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
    )
    artifacts = _render_variant(mutated_graph, config, view_box=view_box)
    task = build_task(
        graph=mutated_graph,
        spec=variant_spec,
        geometry=artifacts.geometry,
        image_ref=f"pairs/{mutated_graph.id}-counterfactual.png",
        svg_hash=artifacts.svg_hash,
        png_hash=artifacts.png_hash,
        seed=config.seed,
        png_width=config.image_width,
        png_height=config.image_height,
        task_id_suffix="counterfactual",
        render_profile=config.image_profile,
        pair_id=pair_id,
        pair_type="topology_counterfactual",
        rewrite_history=_rewrite_history(mutated_graph),
        complexity=compute_complexity(mutated_graph, artifacts.geometry).as_dict(),
        view_box=artifacts.view_box,
    )
    return PairResult(
        task=task,
        artifacts=artifacts,
        pair_id=pair_id,
        pair_type="topology_counterfactual",
        changed_edge_ids=changed_edge_ids,
    )

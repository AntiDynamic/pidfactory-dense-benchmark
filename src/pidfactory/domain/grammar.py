"""Bounded, coverage-driven pattern composition and typed rewrites."""

from __future__ import annotations

from pidfactory.canonical import canonical_hash
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.patterns import (
    BUILDERS,
    DIAGNOSTIC_PATTERNS,
    EXPANDED_PATTERNS,
    LEGACY_PATTERNS,
    build_serial_chain,
)
from pidfactory.domain.rewrites import (
    EXPANDED_OPERATORS,
    LEGACY_OPERATORS,
    RULE_PROFILE,
    ComposedGraph,
    apply_rewrites,
)
from pidfactory.domain.schema import Component, DiagramGraph, PatternId
from pidfactory.domain.seeding import stage_rng


def choose_pattern(patterns: tuple[PatternId, ...], seed: int, attempt_index: int) -> PatternId:
    """Select a pattern with deterministic round-robin coverage."""
    ordered = tuple(sorted(patterns, key=lambda item: item.value))
    return ordered[(seed + attempt_index) % len(ordered)]


def choose_rewrite_steps(seed: int, attempt_index: int, minimum: int, maximum: int) -> int:
    """Choose a bounded rewrite depth from an isolated deterministic stream."""
    if maximum < minimum or minimum < 0:
        raise ValueError("invalid rewrite step bounds")
    if minimum == maximum:
        return minimum
    return stage_rng(seed, attempt_index, "rewrite_steps").randint(minimum, maximum)


def _neutralize_base_markers(graph: DiagramGraph, seed: int) -> DiagramGraph:
    """Use answer-neutral marker labels before rewrite hashes are recorded."""
    marker_ids = [junction.id for junction in graph.junctions]
    crossings = graph.metadata.get("crossing_ids", [])
    if isinstance(crossings, list):
        marker_ids.extend(value for value in crossings if isinstance(value, str))
    assigned: dict[str, str] = {}
    used: set[int] = set()
    for marker_id in sorted(
        marker_ids,
        key=lambda value: canonical_hash([seed, graph.id, value, "marker-order"]),
    ):
        digest = canonical_hash([seed, graph.id, marker_id, "neutral-marker"])
        suffix = 1000 + int(digest[:12], 16) % 9000
        while suffix in used:
            suffix = 1000 + ((suffix - 999) % 9000)
        used.add(suffix)
        assigned[marker_id] = f"M-{suffix}"
    metadata = {**graph.metadata, "marker_label_scheme": "neutral_all_profiles_v2"}
    if isinstance(crossings, list):
        metadata["crossing_ids"] = [
            assigned.get(value, value) if isinstance(value, str) else value for value in crossings
        ]
    return graph.model_copy(
        update={
            "junctions": tuple(
                junction.model_copy(update={"tag": assigned[junction.id]})
                for junction in graph.junctions
            ),
            "metadata": metadata,
        }
    )


def _randomize_component_tags(
    graph: DiagramGraph, *, seed: int, attempt_index: int
) -> DiagramGraph:
    """Assign type-preserving tag numbers independently of graph position.

    Display tags are visible evidence, so builder suffixes must not encode
    route order or path length in any newly generated profile. Component IDs
    and port references are rebuilt before rewrite provenance is created.
    """
    rng = stage_rng(seed, attempt_index, "diagnostic_tag_assignment")
    suffixes = iter(rng.sample(range(1000, 10_000), len(graph.components)))
    component_ids: dict[str, str] = {}
    port_ids: dict[str, str] = {}
    component_updates: list[tuple[Component, str, str]] = []
    for component in graph.components:
        prefix = component.tag.split("-", maxsplit=1)[0]
        tag = f"{prefix}-{next(suffixes)}"
        component_id = tag.replace("-", "")
        component_ids[component.id] = component_id
        component_updates.append((component, tag, component_id))
        for port in component.ports:
            suffix = port.id.removeprefix(f"{component.id}.")
            port_ids[port.id] = f"{component_id}.{suffix}"

    components = tuple(
        component.model_copy(
            update={
                "id": component_id,
                "tag": tag,
                "ports": tuple(
                    port.model_copy(update={"id": port_ids[port.id], "component_id": component_id})
                    for port in component.ports
                ),
                "internal_transitions": tuple(
                    transition.model_copy(
                        update={
                            "source_port_id": port_ids.get(
                                transition.source_port_id, transition.source_port_id
                            ),
                            "target_port_id": port_ids.get(
                                transition.target_port_id, transition.target_port_id
                            ),
                        }
                    )
                    for transition in component.internal_transitions
                ),
            }
        )
        for component, tag, component_id in component_updates
    )
    connections = tuple(
        connection.model_copy(
            update={
                "source": connection.source.model_copy(
                    update={
                        "id": port_ids.get(
                            connection.source.id,
                            component_ids.get(connection.source.id, connection.source.id),
                        )
                    }
                ),
                "target": connection.target.model_copy(
                    update={
                        "id": port_ids.get(
                            connection.target.id,
                            component_ids.get(connection.target.id, connection.target.id),
                        )
                    }
                ),
            }
        )
        for connection in graph.connections
    )
    metadata = dict(graph.metadata)
    hints = metadata.get("layout_hints")
    if isinstance(hints, dict):
        metadata["layout_hints"] = {
            component_ids.get(key, key): value for key, value in hints.items()
        }
    composition = metadata.get("composition_contract")
    if isinstance(composition, dict):
        role_ids = composition.get("role_ids")
        if isinstance(role_ids, dict):
            metadata["composition_contract"] = {
                **composition,
                "role_ids": {
                    role: component_ids.get(component_id, component_id)
                    for role, component_id in role_ids.items()
                    if isinstance(role, str) and isinstance(component_id, str)
                },
            }
    metadata["tag_assignment_scheme"] = "type_prefix_random_suffix_all_profiles_v2"
    return graph.model_copy(
        update={"components": components, "connections": connections, "metadata": metadata}
    ).with_computed_occupancy()


def compose_graph_detailed(
    pattern: PatternId,
    *,
    seed: int,
    attempt_index: int,
    rewrite_steps: int = 0,
    max_components: int = 16,
    operators: tuple[str, ...] = LEGACY_OPERATORS,
    grammar_profile: str = "legacy_v1",
    route_length_edges: int | None = None,
) -> ComposedGraph:
    """Build one semantic graph with its complete rewrite history."""
    allowed_patterns = (
        LEGACY_PATTERNS
        if grammar_profile == "legacy_v1"
        else (PatternId.INDUSTRIAL_DENSE,)
        if grammar_profile == "industrial_dense_v1"
        else (PatternId.INDUSTRIAL_DENSE_V2,)
        if grammar_profile == "industrial_dense_v2"
        else (PatternId.INDUSTRIAL_DENSE_V3,)
        if grammar_profile == "industrial_dense_v3"
        else DIAGNOSTIC_PATTERNS
        if grammar_profile == "diagnostic_v3"
        else EXPANDED_PATTERNS
    )
    allowed_operators = LEGACY_OPERATORS if grammar_profile == "legacy_v1" else EXPANDED_OPERATORS
    if grammar_profile not in {
        "legacy_v1",
        "expanded_v2",
        "diagnostic_v3",
        "industrial_dense_v1",
        "industrial_dense_v2",
        "industrial_dense_v3",
    }:
        raise ValueError(f"unknown grammar profile: {grammar_profile}")
    if pattern not in allowed_patterns:
        raise ValueError(
            f"pattern {pattern.value} requires grammar_profile='expanded_v2' or 'diagnostic_v3'"
        )
    if any(operator not in allowed_operators for operator in operators):
        raise ValueError(f"rewrite operator requires an expanded grammar profile: {operators}")
    if (
        grammar_profile
        in {
            "industrial_dense_v1",
            "industrial_dense_v2",
            "industrial_dense_v3",
        }
        and rewrite_steps != 0
    ):
        raise ValueError("industrial_dense_v1 uses explicit region composition; rewrites must be 0")
    # The v3 industrial profile extends the v2 constructor with one new module
    # choice. Reuse its base stream so the added variation does not also move
    # every historical equipment identity/layout seed.
    rng_pattern = (
        PatternId.INDUSTRIAL_DENSE_V2 if pattern is PatternId.INDUSTRIAL_DENSE_V3 else pattern
    )
    rng = stage_rng(seed, attempt_index, f"graph:{rng_pattern.value}")
    # Nonsequential base numbers avoid a text-only shortcut from regular
    # tag-number arithmetic across images while keeping replay deterministic.
    base_number = 101 + rng.randrange(0, 9000)
    if pattern in {
        PatternId.INDUSTRIAL_DENSE,
        PatternId.INDUSTRIAL_DENSE_V2,
        PatternId.INDUSTRIAL_DENSE_V3,
    }:
        expected_profile = (
            "industrial_dense_v1"
            if pattern is PatternId.INDUSTRIAL_DENSE
            else "industrial_dense_v2"
            if pattern is PatternId.INDUSTRIAL_DENSE_V2
            else "industrial_dense_v3"
        )
        if grammar_profile != expected_profile:
            raise ValueError(
                f"{pattern.value} pattern requires grammar_profile='{expected_profile}'"
            )
        base = BUILDERS[pattern](base_number, rng).with_computed_occupancy()
    elif pattern is PatternId.SERIAL_CHAIN:
        base = build_serial_chain(
            base_number, rng, route_length_edges=route_length_edges
        ).with_computed_occupancy()
    else:
        if route_length_edges is not None:
            raise ValueError("route_length_edges is supported only by the serial_chain pattern")
        base = BUILDERS[pattern](base_number, rng).with_computed_occupancy()
    base = base.model_copy(
        update={"metadata": {**base.metadata, "grammar_profile": grammar_profile}}
    )
    # Apply identity normalization on the common generation path. Historical
    # artifacts remain immutable; all newly generated profiles receive the
    # same protection against suffix arithmetic and marker-class shortcuts.
    base = _randomize_component_tags(base, seed=seed, attempt_index=attempt_index)
    base = _neutralize_base_markers(base, seed)
    if rewrite_steps <= 0:
        unchanged = base.model_copy(
            update={
                "metadata": {
                    **base.metadata,
                    "rewrite_history": [],
                    "rewrite_rejected_attempts": [],
                    "rule_profile": RULE_PROFILE,
                }
            }
        )
        return ComposedGraph(graph=unchanged, rewrite_history=(), rejected_attempts=())
    composed = apply_rewrites(
        base,
        seed=seed,
        attempt_index=attempt_index,
        steps=rewrite_steps,
        max_components=max_components,
        operators=operators,
    )
    expanded_graph = _neutralize_base_markers(composed.graph, seed)
    rewrite_history = list(composed.rewrite_history)
    if rewrite_history:
        rewrite_history[-1] = rewrite_history[-1].model_copy(
            update={"destination_graph_hash": semantic_graph_hash(expanded_graph)}
        )
    metadata = {
        **expanded_graph.metadata,
        "grammar_profile": grammar_profile,
        "rewrite_history": [record.model_dump(mode="json") for record in rewrite_history],
    }
    expanded_graph = expanded_graph.model_copy(update={"metadata": metadata})
    return ComposedGraph(
        graph=expanded_graph,
        rewrite_history=tuple(rewrite_history),
        rejected_attempts=composed.rejected_attempts,
    )


def compose_graph(
    pattern: PatternId,
    *,
    seed: int,
    attempt_index: int,
    rewrite_steps: int = 0,
    max_components: int = 16,
    operators: tuple[str, ...] = LEGACY_OPERATORS,
    grammar_profile: str = "legacy_v1",
) -> DiagramGraph:
    """Build one semantic graph from an approved pattern and stage RNG.

    The default keeps the original six fixed motifs for backward compatibility.
    Generation passes a bounded rewrite depth to exercise the typed grammar.
    """
    return compose_graph_detailed(
        pattern,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_steps=rewrite_steps,
        max_components=max_components,
        operators=operators,
        grammar_profile=grammar_profile,
    ).graph


__all__ = [
    "choose_pattern",
    "choose_rewrite_steps",
    "compose_graph",
    "compose_graph_detailed",
]

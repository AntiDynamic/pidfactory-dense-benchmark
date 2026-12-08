"""Property and metamorphic tests for determinism and graph invariants."""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pidfactory.canonical import canonical_hash
from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.graph import reachable, reachable_by_enumeration, semantic_graph_hash
from pidfactory.domain.patterns import LEGACY_PATTERNS
from pidfactory.domain.schema import PatternId, QuestionFamily
from pidfactory.domain.seeding import stage_rng, stage_seed
from pidfactory.oracle import generate_question
from pidfactory.pairs import make_counterfactual_specs
from pidfactory.pipeline import prepare_graph_geometry, render_graph, validate_artifacts
from pidfactory.validate import validate_graph


@settings(max_examples=25, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(min_value=0, max_value=100_000))
def test_stage_seed_is_deterministic_and_stage_specific(seed: int) -> None:
    assert stage_seed(seed, 3, "graph:transfer") == stage_seed(seed, 3, "graph:transfer")
    assert stage_seed(seed, 3, "graph:transfer") != stage_seed(seed, 3, "question")
    first = stage_rng(seed, 3, "question").random()
    second = stage_rng(seed, 3, "question").random()
    assert first == second


@settings(max_examples=25)
@given(values=st.lists(st.text(max_size=12), max_size=8), number=st.integers())
def test_canonical_hash_is_order_insensitive(values: list[str], number: int) -> None:
    first = canonical_hash({"b": number, "a": values})
    second = canonical_hash({"a": values, "b": number})
    assert first == second


@settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(min_value=0, max_value=10_000), attempt=st.integers(0, 20))
def test_every_generated_graph_has_compatible_ports(seed: int, attempt: int) -> None:
    for pattern in LEGACY_PATTERNS:
        graph = compose_graph(pattern, seed=seed, attempt_index=attempt)
        report = validate_graph(graph)
        assert report.ok, (pattern.value, report.failed_codes())
        for connection in graph.connections:
            for endpoint in (connection.source, connection.target):
                if endpoint.kind == "port":
                    assert endpoint.id in graph.port_map()
                else:
                    assert endpoint.id in graph.junction_map()


def test_reachability_cross_check_holds_for_every_pattern() -> None:
    for pattern in LEGACY_PATTERNS:
        graph = compose_graph(pattern, seed=42, attempt_index=0)
        ids = [component.id for component in graph.components]
        for source in ids:
            for target in ids:
                assert reachable(graph, source, target) == reachable_by_enumeration(
                    graph, source, target
                )


def test_layout_mirror_preserves_semantics_and_validates() -> None:
    config = GeneratorConfig(seed=42, count=1)
    for pattern in LEGACY_PATTERNS:
        graph = compose_graph(pattern, seed=42, attempt_index=0)
        spec = generate_question(graph, tuple(QuestionFamily), seed=42, sample_index=0)
        assert spec is not None
        mirrored, _ = prepare_graph_geometry(
            graph.model_copy(update={"layout_key": "mirror"}),
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            layout_key="mirror",
        )
        assert semantic_graph_hash(graph) == semantic_graph_hash(mirrored)
        artifacts = render_graph(
            mirrored,
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            png_width=config.image_width,
            png_height=config.image_height,
        )
        reports = validate_artifacts(
            artifacts, spec, png_width=config.image_width, png_height=config.image_height
        )
        assert all(report.ok for report in reports.values()), (
            pattern.value,
            {name: report.failed_codes() for name, report in reports.items()},
        )


def test_counterfactual_removes_one_route_and_flips_oracle() -> None:
    config = GeneratorConfig(seed=42, count=1)
    for pattern in (PatternId.BYPASS, PatternId.EXCHANGER_BYPASS):
        graph = compose_graph(pattern, seed=42, attempt_index=0)
        pair = make_counterfactual_specs(graph)
        assert pair is not None
        before, after, mutated, changed_edges = pair
        assert before.answer is True
        assert after.answer is False
        assert len(changed_edges) == 2
        assert len(mutated.components) == len(graph.components) - 1
        artifacts = render_graph(
            mutated,
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            png_width=config.image_width,
            png_height=config.image_height,
        )
        reports = validate_artifacts(
            artifacts, after, png_width=config.image_width, png_height=config.image_height
        )
        assert all(report.ok for report in reports.values()), (
            pattern.value,
            {name: report.failed_codes() for name, report in reports.items()},
        )

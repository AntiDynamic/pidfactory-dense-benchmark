"""Negative fixtures that mutate real graphs, questions, SVG and images."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import RenderedCase

from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import EdgeKind, Endpoint, PatternId, PortRole
from pidfactory.domain.seeding import stage_rng
from pidfactory.oracle import AnswerType, QuestionFamily, QuestionSpec, make_count
from pidfactory.validate import (
    validate_geometry,
    validate_graph,
    validate_image,
    validate_oracle,
    validate_task,
)


def _first_process_connection(case: RenderedCase):
    return next(
        connection
        for connection in case.graph.connections
        if connection.kind.value == "process_pipe"
    )


def test_bad_port_process_pipe_to_signal_port_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.MEASUREMENT_CONTROL, 42, 0)
    signal_port = next(
        port for port in case.graph.port_map().values() if port.medium.value == "signal"
    )
    connection = _first_process_connection(case)
    mutated = case.graph.model_copy(
        update={
            "connections": tuple(
                connection.model_copy(update={"source": Endpoint(kind="port", id=signal_port.id)})
                if item.id == connection.id
                else item
                for item in case.graph.connections
            )
        }
    )
    report = validate_graph(mutated)
    assert "incompatible_port" in report.failed_codes()


def test_reversed_process_port_role_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    assert validate_graph(case.graph).ok
    connection = _first_process_connection(case)
    wrong_target = next(
        port
        for port in case.graph.port_map().values()
        if port.role is PortRole.PROCESS_OUT and port.id != connection.source.id
    )
    changed = connection.model_copy(update={"target": Endpoint(kind="port", id=wrong_target.id)})
    graph = case.graph.model_copy(
        update={
            "connections": tuple(
                changed if item.id == connection.id else item for item in case.graph.connections
            )
        }
    ).with_computed_occupancy()

    report = validate_graph(graph)
    assert "incompatible_port_role" in report.failed_codes()


def test_reversed_control_signal_port_roles_are_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.MEASUREMENT_CONTROL, 42, 0)
    assert validate_graph(case.graph).ok
    connection = next(
        item for item in case.graph.connections if item.kind is EdgeKind.CONTROL_SIGNAL
    )
    reversed_connection = connection.model_copy(
        update={"source": connection.target, "target": connection.source}
    )
    graph = case.graph.model_copy(
        update={
            "connections": tuple(
                reversed_connection if item.id == connection.id else item
                for item in case.graph.connections
            )
        }
    ).with_computed_occupancy()

    report = validate_graph(graph)
    assert "incompatible_port_role" in report.failed_codes()


def test_reversed_measurement_association_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.MEASUREMENT_CONTROL, 42, 0)
    assert validate_graph(case.graph).ok
    connection = next(
        item for item in case.graph.connections if item.kind is EdgeKind.MEASUREMENT_LINK
    )
    reversed_connection = connection.model_copy(
        update={"source": connection.target, "target": connection.source}
    )
    graph = case.graph.model_copy(
        update={
            "connections": tuple(
                reversed_connection if item.id == connection.id else item
                for item in case.graph.connections
            )
        }
    ).with_computed_occupancy()

    report = validate_graph(graph)
    assert "invalid_measurement_association" in report.failed_codes()


def test_missing_port_endpoint_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    connection = _first_process_connection(case)
    mutated = case.graph.model_copy(
        update={
            "connections": tuple(
                connection.model_copy(update={"source": Endpoint(kind="port", id="DOES.NOT.EXIST")})
                if item.id == connection.id
                else item
                for item in case.graph.connections
            )
        }
    )
    report = validate_graph(mutated)
    assert "dangling_endpoint" in report.failed_codes()


def test_duplicate_display_tag_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.SPLIT_MERGE, 42, 0)
    first = case.graph.components[0]
    second = case.graph.components[-1]
    mutated_components = tuple(
        component.model_copy(update={"tag": first.tag}) if component.id == second.id else component
        for component in case.graph.components
    )
    report = validate_graph(case.graph.model_copy(update={"components": mutated_components}))
    assert "ambiguous_tag" in report.failed_codes()


def test_unreferenced_junction_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.BYPASS, 42, 0)
    junction_id = case.graph.junctions[0].id
    remaining = tuple(
        connection
        for connection in case.graph.connections
        if junction_id
        not in {
            case.graph.endpoint_owner_id(endpoint)
            for endpoint in (connection.source, connection.target)
        }
    )
    report = validate_graph(case.graph.model_copy(update={"connections": remaining}))
    assert "unreferenced_junction" in report.failed_codes()


def test_wrong_reference_answer_is_rejected() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    spec = make_count(graph, stage_rng(42, 0, "question"))
    assert spec is not None
    wrong_value = int(spec.answer) + 1
    mutated = spec.model_copy(update={"answer": wrong_value, "accepted_answers": (wrong_value,)})
    report = validate_oracle(graph, mutated)
    assert "oracle_mismatch" in report.failed_codes()


def test_ambiguous_multi_route_question_is_rejected() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    inlet = next(component for component in graph.components if component.type.value == "inlet")
    outlet = next(component for component in graph.components if component.type.value == "outlet")
    spec = QuestionSpec(
        family=QuestionFamily.PATH,
        prompt="Which single route is the process path?",
        answer=2,
        answer_type=AnswerType.INTEGER,
        accepted_answers=(2,),
        solution="Ambiguous fixture.",
        program="reachable_process",
        arguments={"source_id": inlet.id, "target_id": outlet.id},
    )
    report = validate_oracle(graph, spec)
    assert "ambiguous_question" in report.failed_codes()


def test_unsafe_scope_question_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    spec = case.spec.model_copy(update={"prompt": "Is this plant safe to operate?"})
    report = validate_graph(case.graph, spec=spec)
    assert "unsupported_external_evidence" in report.failed_codes()


def test_unknown_question_reference_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    spec = case.spec.model_copy(update={"component_ids": ("NO-SUCH-COMPONENT",)})
    report = validate_graph(case.graph, spec=spec)
    assert "unknown_reference" in report.failed_codes()


def test_signal_line_mutated_to_process_style_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.MEASUREMENT_CONTROL, 42, 0)
    mutated_svg = case.artifacts.svg_text.replace("#2563eb", "#111827")
    report = validate_geometry(case.graph, case.artifacts.geometry, mutated_svg)
    assert "line_style_ambiguous" in report.failed_codes()


def test_occluded_tag_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    tag = case.graph.components[0].tag
    mutated_svg = case.artifacts.svg_text.replace(tag, "TAG-REMOVED")
    report = validate_geometry(case.graph, case.artifacts.geometry, mutated_svg)
    assert "missing_svg_text" in report.failed_codes()


def test_missing_junction_marker_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.BYPASS, 42, 0)
    mutated_svg = case.artifacts.svg_text.replace('data-role="junction"', 'data-role="removed"')
    report = validate_geometry(case.graph, case.artifacts.geometry, mutated_svg)
    assert "junction_not_rendered" in report.failed_codes()


def test_missing_crossing_marker_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.CROSSING, 42, 0)
    mutated_svg = case.artifacts.svg_text.replace('data-role="crossing"', 'data-role="removed"')
    report = validate_geometry(case.graph, case.artifacts.geometry, mutated_svg)
    assert "junction_not_rendered" in report.failed_codes()


def test_duplicate_task_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    task = {
        "question": case.spec.prompt,
        "diagram_id": case.graph.id,
        "answer": case.spec.answer,
        "answer_type": case.spec.answer_type.value,
        "accepted_answers": list(case.spec.accepted_answers),
        "solution": case.spec.solution,
        "question_family": case.spec.family.value,
        "oracle": case.spec.grounding_dict(),
        "visual_evidence": {},
        "difficulty": {},
    }
    seen = set()
    first = validate_task(task, spec=case.spec, image_ref="diagrams/a.png", seen_fingerprints=seen)
    second = validate_task(task, spec=case.spec, image_ref="diagrams/a.png", seen_fingerprints=seen)
    assert first.ok
    assert "near_duplicate" in second.failed_codes()


def test_corrupt_png_is_rejected(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    report = validate_image(b"corrupted", width=1600, height=1000, geometry=case.artifacts.geometry)
    assert "png_decode_failed" in report.failed_codes()

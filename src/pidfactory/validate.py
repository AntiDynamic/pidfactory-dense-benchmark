"""Independent validation layers for graph, geometry, image, oracle, and task.

Validators return structured reports with stable rejection codes. They operate on
artifacts produced by the generator, and geometry checks parse the final SVG
rather than trusting renderer instructions alone.
"""

from __future__ import annotations

from collections import Counter
from enum import StrEnum
from io import BytesIO
from typing import Any
from xml.etree import ElementTree

from PIL import Image
from pydantic import BaseModel, ConfigDict

from pidfactory.domain.graph import process_projection
from pidfactory.domain.schema import (
    ComponentType,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    PortRole,
)
from pidfactory.domain.symbol_legend import SYMBOL_LEGEND_VERSION
from pidfactory.layout.framing import ViewBox, compute_content_view_box
from pidfactory.layout.geometry import GeometryIR
from pidfactory.layout.quality import FATAL_VISUAL_CODES
from pidfactory.oracle import QuestionSpec, normalize_answer
from pidfactory.oracle_registry import (
    OracleArgumentError,
    UnknownOracleProgram,
    evaluate_oracle,
    oracle_family,
)

REJECTION_CODES = {
    "duplicate_id",
    "ambiguous_tag",
    "dangling_endpoint",
    "incompatible_port",
    "incompatible_port_role",
    "invalid_measurement_association",
    "invalid_port_occupancy",
    "unreferenced_junction",
    "disconnected_component",
    "unintended_junction",
    "junction_not_rendered",
    "line_style_ambiguous",
    "label_out_of_bounds",
    "raster_text_route_collision",
    "component_out_of_bounds",
    "svg_parse_failed",
    "missing_svg_text",
    "png_decode_failed",
    "png_wrong_size",
    "png_blank",
    "oracle_mismatch",
    "unknown_reference",
    "ambiguous_question",
    "answer_leakage",
    "unsupported_external_evidence",
    "near_duplicate",
    "unknown_oracle_program",
    "oracle_argument_invalid",
    "png_label_unreadable",
    "visual_quality_violation",
    "visual_quality_report_invalid",
    "raster_line_style_ambiguous",
    "raster_label_unreadable",
    "layout_infeasible",
    "pair_visual_quality",
    "visual_quality_report_mismatch",
    "visual_quality_report_missing",
}
REJECTION_CODES.update(FATAL_VISUAL_CODES)


class CheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class CheckResult(BaseModel):
    """One atomic validation check."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    status: CheckStatus
    detail: str = ""
    code: str = ""


class ValidationReport(BaseModel):
    """A named layer of validation checks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    layer: str
    checks: tuple[CheckResult, ...]

    @property
    def ok(self) -> bool:
        return all(check.status is not CheckStatus.FAILED for check in self.checks)

    def failed_codes(self) -> list[str]:
        return sorted({check.code for check in self.checks if check.status is CheckStatus.FAILED})

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "ok": self.ok,
            "checks": [check.model_dump(mode="json") for check in self.checks],
        }


def _check(name: str, condition: bool, code: str, detail: str = "") -> CheckResult:
    return CheckResult(
        name=name,
        status=CheckStatus.PASSED if condition else CheckStatus.FAILED,
        code="" if condition else code,
        detail=detail,
    )


def _endpoint_kind_ok(graph: DiagramGraph, endpoint: Endpoint, expected: set[str]) -> bool:
    if endpoint.kind == "junction":
        return "junction" in expected and endpoint.id in graph.junction_map()
    port = graph.port_map().get(endpoint.id)
    return port is not None and port.medium.value in expected


def validate_graph(
    graph: DiagramGraph,
    *,
    spec: QuestionSpec | None = None,
) -> ValidationReport:
    """Layer A: semantic and engineering consistency of the typed graph."""
    checks: list[CheckResult] = []

    component_ids = [component.id for component in graph.components]
    connection_ids = [connection.id for connection in graph.connections]
    transition_ids = [
        transition.id
        for component in graph.components
        for transition in component.internal_transitions
    ]
    all_ids = (
        component_ids
        + [junction.id for junction in graph.junctions]
        + connection_ids
        + transition_ids
    )
    checks.append(_check("unique_ids", len(all_ids) == len(set(all_ids)), "duplicate_id"))

    tags = [component.tag for component in graph.components] + [
        junction.tag for junction in graph.junctions
    ]
    checks.append(_check("unique_tags", len(tags) == len(set(tags)), "ambiguous_tag"))

    port_ids = [port.id for component in graph.components for port in component.ports]
    checks.append(_check("unique_port_ids", len(port_ids) == len(set(port_ids)), "duplicate_id"))

    dangling: list[str] = []
    incompatible: list[str] = []
    incompatible_roles: list[str] = []
    invalid_measurements: list[str] = []
    incompatible_circuits: list[str] = []
    expected_medium = {
        EdgeKind.PROCESS_PIPE: {"process", "junction"},
        EdgeKind.UTILITY_PIPE: {"utility"},
        EdgeKind.MEASUREMENT_LINK: {"signal", "junction"},
        EdgeKind.CONTROL_SIGNAL: {"signal"},
    }
    expected_roles = {
        EdgeKind.PROCESS_PIPE: (PortRole.PROCESS_OUT, PortRole.PROCESS_IN),
        EdgeKind.UTILITY_PIPE: (PortRole.UTILITY_OUT, PortRole.UTILITY_IN),
        EdgeKind.MEASUREMENT_LINK: (PortRole.MEASUREMENT, PortRole.MEASUREMENT),
        EdgeKind.CONTROL_SIGNAL: (PortRole.SIGNAL_OUT, PortRole.SIGNAL_IN),
    }
    component_types = graph.component_map()
    for connection in graph.connections:
        endpoints = (connection.source, connection.target)
        for endpoint, expected_role in zip(endpoints, expected_roles[connection.kind], strict=True):
            if (endpoint.kind == "junction" and endpoint.id not in graph.junction_map()) or (
                endpoint.kind == "port" and endpoint.id not in graph.port_map()
            ):
                dangling.append(endpoint.id)
            if not _endpoint_kind_ok(graph, endpoint, expected_medium[connection.kind]):
                incompatible.append(f"{connection.id}:{endpoint.id}")
            if endpoint.kind == "port":
                port = graph.port_map().get(endpoint.id)
                if port is not None and port.role is not expected_role:
                    incompatible_roles.append(
                        f"{connection.id}:{endpoint.id}:{port.role.value}!={expected_role.value}"
                    )
        source_port = graph.port_map().get(connection.source.id)
        target_port = graph.port_map().get(connection.target.id)
        if (
            source_port is not None
            and target_port is not None
            and source_port.medium is target_port.medium
            and source_port.circuit_id is not None
            and target_port.circuit_id is not None
            and source_port.circuit_id != target_port.circuit_id
        ):
            incompatible_circuits.append(connection.id)
        if connection.kind is EdgeKind.MEASUREMENT_LINK:
            source_owner = graph.endpoint_owner_id(connection.source)
            target_owner = graph.endpoint_owner_id(connection.target)
            source_component = component_types.get(source_owner)
            target_component = component_types.get(target_owner)
            if not (
                source_component is not None
                and source_component.type is ComponentType.VESSEL
                and target_component is not None
                and target_component.type is ComponentType.PRESSURE_TRANSMITTER
            ):
                invalid_measurements.append(connection.id)
    checks.append(_check("no_dangling_endpoints", not dangling, "dangling_endpoint", str(dangling)))
    checks.append(
        _check("compatible_port_media", not incompatible, "incompatible_port", str(incompatible))
    )
    checks.append(
        _check(
            "connection_port_roles_match_direction",
            not incompatible_roles,
            "incompatible_port_role",
            str(incompatible_roles),
        )
    )
    checks.append(
        _check(
            "measurement_link_is_vessel_to_pressure_transmitter",
            not invalid_measurements,
            "invalid_measurement_association",
            str(invalid_measurements),
        )
    )
    checks.append(
        _check(
            "connections_preserve_declared_circuits",
            not incompatible_circuits,
            "incompatible_circuit",
            str(sorted(incompatible_circuits)),
        )
    )

    invalid_transitions: list[str] = []
    duplicate_side_offsets: list[str] = []
    port_map = graph.port_map()
    allowed_transition_roles = {
        PortRole.PROCESS_IN: PortRole.PROCESS_OUT,
        PortRole.UTILITY_IN: PortRole.UTILITY_OUT,
    }
    for component in graph.components:
        offsets_by_side: dict[str, set[float]] = {}
        for port in component.ports:
            offsets = offsets_by_side.setdefault(port.side, set())
            if port.offset in offsets:
                duplicate_side_offsets.append(f"{component.id}:{port.side}:{port.offset:g}")
            offsets.add(port.offset)
        for transition in component.internal_transitions:
            source_port = port_map.get(transition.source_port_id)
            target_port = port_map.get(transition.target_port_id)
            if not (
                source_port is not None
                and target_port is not None
                and source_port.component_id == component.id
                and target_port.component_id == component.id
                and source_port.medium is transition.medium
                and target_port.medium is transition.medium
                and source_port.circuit_id == transition.circuit_id
                and target_port.circuit_id == transition.circuit_id
                and allowed_transition_roles.get(source_port.role) is target_port.role
            ):
                invalid_transitions.append(transition.id)
    checks.append(
        _check(
            "internal_transitions_are_typed_and_local",
            not invalid_transitions,
            "invalid_internal_transition",
            str(sorted(invalid_transitions)),
        )
    )
    checks.append(
        _check(
            "same_side_ports_have_distinct_attachments",
            not duplicate_side_offsets,
            "overlapping_port_offsets",
            str(sorted(duplicate_side_offsets)),
        )
    )

    occupancy_counts = Counter(
        endpoint.id
        for connection in graph.connections
        for endpoint in (connection.source, connection.target)
        if endpoint.kind == "port"
    )
    occupancy_mismatch = sorted(
        port.id
        for port in graph.port_map().values()
        if port.occupancy != occupancy_counts.get(port.id, 0)
    )
    checks.append(
        _check(
            "port_occupancy_matches_connections",
            not occupancy_mismatch,
            "invalid_port_occupancy",
            str(occupancy_mismatch),
        )
    )

    used_junctions = {
        graph.endpoint_owner_id(endpoint)
        for connection in graph.connections
        for endpoint in (connection.source, connection.target)
        if endpoint.kind == "junction"
    }
    unreferenced = sorted(set(graph.junction_map()) - used_junctions)
    checks.append(
        _check(
            "junctions_are_referenced",
            not unreferenced,
            "unreferenced_junction",
            str(unreferenced),
        )
    )

    projection = process_projection(graph)
    disconnected = sorted(
        component.id for component in graph.components if component.id not in projection
    )
    checks.append(
        _check(
            "components_on_process_network",
            not disconnected,
            "disconnected_component",
            str(disconnected),
        )
    )

    no_process_edges = sorted(
        component.id
        for component in graph.components
        if component.type is not ComponentType.PRESSURE_TRANSMITTER
        and component.type is not ComponentType.CONTROLLER
        and not any(
            connection.kind is EdgeKind.PROCESS_PIPE
            and graph.endpoint_owner_id(endpoint) == component.id
            for connection in graph.connections
            for endpoint in (connection.source, connection.target)
        )
    )
    checks.append(
        _check(
            "process_components_connected",
            not no_process_edges,
            "disconnected_component",
            str(no_process_edges),
        )
    )

    checks.append(
        _check(
            "legend_declared",
            graph.legend_version == SYMBOL_LEGEND_VERSION and bool(graph.assumptions),
            "line_style_ambiguous",
        )
    )

    if spec is not None:
        declared_crossings = graph.metadata.get("crossing_ids", [])
        known_crossing_ids = (
            {item for item in declared_crossings if isinstance(item, str)}
            if isinstance(declared_crossings, list)
            else set()
        )
        known_ids = set(all_ids) | known_crossing_ids
        referenced = set(spec.component_ids)
        unknown = sorted(referenced - known_ids)
        checks.append(
            _check("question_references_exist", not unknown, "unknown_reference", str(unknown))
        )
        unsafe_tokens = ("safe", "sizing", "capacity", "fit for human", " IEC ", "61511")
        prompt_lower = spec.prompt.lower()
        unsafe = [token for token in unsafe_tokens if token.strip().lower() in prompt_lower]
        checks.append(
            _check(
                "question_scope_supported",
                not unsafe,
                "unsupported_external_evidence",
                str(unsafe),
            )
        )

    return ValidationReport(layer="graph", checks=tuple(checks))


def validate_geometry(
    graph: DiagramGraph,
    geometry: GeometryIR,
    svg_text: str,
) -> ValidationReport:
    """Layer B: geometry and SVG consistency, independent of renderer intent."""
    checks: list[CheckResult] = []

    width, height = geometry.canvas.width, geometry.canvas.height
    out_of_bounds = [
        component_id
        for component_id, box in geometry.component_boxes.items()
        if box.x < 0 or box.y < 0 or box.x + box.width > width or box.y + box.height > height
    ]
    checks.append(
        _check(
            "components_within_canvas",
            not out_of_bounds,
            "component_out_of_bounds",
            str(out_of_bounds),
        )
    )

    bad_labels = [
        label.owner_id
        for label in geometry.labels
        if label.rect.x < 0
        or label.rect.y < 0
        or label.rect.x + label.rect.width > width
        or label.rect.y + label.rect.height > height
    ]
    checks.append(
        _check("labels_within_canvas", not bad_labels, "label_out_of_bounds", str(bad_labels))
    )

    declared_raw = graph.metadata.get("crossing_ids", [])
    declared = (
        [item for item in declared_raw if isinstance(item, str)]
        if isinstance(declared_raw, list)
        else []
    )
    crossing_match = len(geometry.crossings) == len(declared)
    checks.append(
        _check(
            "crossings_match_declaration",
            crossing_match,
            "unintended_junction",
            f"rendered={len(geometry.crossings)} declared={len(declared)}",
        )
    )

    if declared:
        rendered_ids = {crossing.id for crossing in geometry.crossings}
        id_match = set(declared) == rendered_ids
        checks.append(
            _check("crossing_markers_labeled", id_match, "junction_not_rendered", str(rendered_ids))
        )
    else:
        checks.append(
            CheckResult(
                name="crossing_markers_labeled",
                status=CheckStatus.SKIPPED,
                detail="pattern declares no crossing markers",
            )
        )

    missing_text = [
        tag
        for tag in [component.tag for component in graph.components]
        + [junction.tag for junction in graph.junctions]
        if tag not in svg_text
    ]
    checks.append(
        _check("svg_contains_all_tags", not missing_text, "missing_svg_text", str(missing_text))
    )

    has_process_style = "#111827" in svg_text
    has_signal_style = "#2563eb" in svg_text
    checks.append(
        _check(
            "line_styles_distinguishable",
            has_process_style and has_signal_style,
            "line_style_ambiguous",
        )
    )

    junction_dots = svg_text.count('data-role="junction"')
    enough_dots = junction_dots >= len(graph.junctions)
    checks.append(
        _check(
            "junctions_have_markers",
            enough_dots,
            "junction_not_rendered",
            f"markers={junction_dots} junctions={len(graph.junctions)}",
        )
    )

    crossing_markers = svg_text.count('data-role="crossing"')
    if declared:
        checks.append(
            _check(
                "crossing_markers_rendered",
                crossing_markers >= len(declared),
                "junction_not_rendered",
                f"segments={crossing_markers} crossings={len(declared)}",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="crossing_markers_rendered",
                status=CheckStatus.SKIPPED,
                detail="pattern declares no crossing markers",
            )
        )

    view_box_ok = False
    try:
        root = ElementTree.fromstring(svg_text)
        parts = (root.get("viewBox") or "").replace(",", " ").split()
        if len(parts) == 4:
            values = [float(part) for part in parts]
            view_box_ok = values[2] > 0 and values[3] > 0
    except (ElementTree.ParseError, ValueError):
        view_box_ok = False
    checks.append(_check("svg_has_viewbox", view_box_ok, "svg_parse_failed"))

    return ValidationReport(layer="geometry", checks=tuple(checks))


def validate_image(
    png_bytes: bytes,
    *,
    width: int,
    height: int,
    geometry: GeometryIR,
    view_box: ViewBox | None = None,
    edge_kinds: set[EdgeKind] | None = None,
) -> ValidationReport:
    """Layer B (raster): PNG decodes, matches size, and is not blank."""
    checks: list[CheckResult] = []
    try:
        with Image.open(BytesIO(png_bytes)) as image:
            image.load()
            actual = image.size
            colors = image.convert("RGB").getcolors(maxcolors=1_000_000)
            distinct = len(colors) if colors is not None else 1_000_000
    except Exception as exc:  # pragma: no cover - depends on Pillow decoding
        return ValidationReport(
            layer="image",
            checks=(
                CheckResult(
                    name="png_decodes",
                    status=CheckStatus.FAILED,
                    code="png_decode_failed",
                    detail=str(exc)[:200],
                ),
            ),
        )
    checks.append(CheckResult(name="png_decodes", status=CheckStatus.PASSED))
    checks.append(
        _check(
            "png_expected_size",
            actual == (width, height),
            "png_wrong_size",
            f"expected={(width, height)} actual={actual}",
        )
    )
    checks.append(_check("png_not_blank", distinct > 16, "png_blank", f"distinct={distinct}"))

    frame = view_box or compute_content_view_box(geometry, png_width=width, png_height=height)
    scale_x = width / frame.width
    scale_y = height / frame.height

    def pixel_x(value: float) -> float:
        return (value - frame.x) * scale_x

    def pixel_y(value: float) -> float:
        return (value - frame.y) * scale_y

    bad_box = [
        label.owner_id
        for label in geometry.labels
        if pixel_x(label.rect.x) < 0
        or pixel_y(label.rect.y) < 0
        or pixel_x(label.rect.x + label.rect.width) > width
        or pixel_y(label.rect.y + label.rect.height) > height
    ]
    checks.append(
        _check("raster_labels_in_frame", not bad_box, "label_out_of_bounds", str(bad_box))
    )

    # Pixel-space checks are deliberately independent of SVG text: the submitted
    # artifact is the raster, so tags must still leave readable dark pixels and
    # the three declared line kinds must remain distinguishable after scaling.
    with Image.open(BytesIO(png_bytes)) as raster:
        gray = raster.convert("L")
        unreadable: list[str] = []
        for label in geometry.labels:
            rect = label.rect
            left = max(0, int(pixel_x(rect.x)) - 2)
            top = max(0, int(pixel_y(rect.y)) - 2)
            right = min(gray.width, int(pixel_x(rect.x + rect.width)) + 2)
            bottom = min(gray.height, int(pixel_y(rect.y + rect.height)) + 2)
            if right <= left or bottom <= top:
                unreadable.append(label.owner_id)
                continue
            extrema: Any = gray.crop((left, top, right, bottom)).getextrema()
            if isinstance(extrema, tuple):
                minimum, maximum = int(extrema[0]), int(extrema[1])
            else:
                minimum = maximum = int(extrema)
            if minimum > 160 or maximum - minimum < 40:
                unreadable.append(label.owner_id)
        checks.append(
            _check(
                "raster_labels_have_contrast",
                not unreadable,
                "raster_label_unreadable",
                str(unreadable),
            )
        )

        expected_colors = (
            (17, 24, 39),
            (180, 83, 9),
            (21, 128, 61),
            (37, 99, 235),
        )
        required_styles = (
            True if edge_kinds is None else EdgeKind.PROCESS_PIPE in edge_kinds,
            False if edge_kinds is None else EdgeKind.UTILITY_PIPE in edge_kinds,
            True if edge_kinds is None else EdgeKind.MEASUREMENT_LINK in edge_kinds,
            True if edge_kinds is None else EdgeKind.CONTROL_SIGNAL in edge_kinds,
        )
        color_counts = [0, 0, 0, 0]
        raw_colors = raster.convert("RGB").getcolors(maxcolors=1_000_000)
        colors = raw_colors if raw_colors is not None else []
        for count, color in colors:
            rgb: Any = color
            red, green, blue = int(rgb[0]), int(rgb[1]), int(rgb[2])
            for index, expected in enumerate(expected_colors):
                distance = (
                    (red - expected[0]) ** 2
                    + (green - expected[1]) ** 2
                    + (blue - expected[2]) ** 2
                )
                if distance < 900:
                    color_counts[index] += count
        checks.append(
            _check(
                "raster_line_styles_distinguishable",
                all(
                    count >= 5
                    for count, required in zip(color_counts, required_styles, strict=True)
                    if required
                ),
                "raster_line_style_ambiguous",
                f"counts={color_counts} required={required_styles}",
            )
        )
    return ValidationReport(layer="image", checks=tuple(checks))


def validate_oracle(graph: DiagramGraph, spec: QuestionSpec) -> ValidationReport:
    """Layer C: recompute every reference answer; unknown programs fail closed."""
    from pidfactory.domain.graph import enumerate_process_paths_bounded

    checks: list[CheckResult] = []
    try:
        result = evaluate_oracle(graph, spec.program, spec.arguments)
    except UnknownOracleProgram as exc:
        checks.append(_check("oracle_program_known", False, "unknown_oracle_program", str(exc)))
        return ValidationReport(layer="oracle", checks=tuple(checks))
    except OracleArgumentError as exc:
        checks.extend(
            [
                _check("oracle_program_known", True, "unknown_oracle_program"),
                _check("oracle_arguments_valid", False, "oracle_argument_invalid", str(exc)),
            ]
        )
        return ValidationReport(layer="oracle", checks=tuple(checks))
    checks.extend(
        [
            _check("oracle_program_known", True, "unknown_oracle_program"),
            _check("oracle_arguments_valid", True, "oracle_argument_invalid"),
        ]
    )

    checks.append(
        _check(
            "oracle_answer_matches",
            result.answer == spec.answer,
            "oracle_mismatch",
            f"recomputed={result.answer!r} stored={spec.answer!r}",
        )
    )
    checks.append(
        _check(
            "oracle_answer_type_matches",
            result.answer_type is spec.answer_type,
            "oracle_mismatch",
            f"recomputed={result.answer_type.value} stored={spec.answer_type.value}",
        )
    )
    checks.append(
        _check(
            "oracle_family_matches",
            oracle_family(spec.program) is spec.family,
            "oracle_mismatch",
            f"program={spec.program} family={spec.family.value}",
        )
    )

    expected = normalize_answer(result.answer, result.answer_type)
    inconsistent = [
        item
        for item in spec.accepted_answers
        if normalize_answer(item, spec.answer_type) != expected
    ]
    checks.append(
        _check(
            "accepted_answers_consistent",
            not inconsistent and bool(spec.accepted_answers),
            "oracle_mismatch",
            str(inconsistent),
        )
    )

    declared_crossings = graph.metadata.get("crossing_ids", [])
    known_crossing_ids = (
        {item for item in declared_crossings if isinstance(item, str)}
        if isinstance(declared_crossings, list)
        else set()
    )
    known_ids = set(graph.component_map()) | set(graph.junction_map()) | known_crossing_ids
    unknown_ids = sorted(set(spec.component_ids) - known_ids)
    checks.append(
        _check(
            "oracle_component_references_exist",
            not unknown_ids,
            "unknown_reference",
            str(unknown_ids),
        )
    )
    known_edges = set(graph.connection_map())
    unknown_edges = sorted(set(spec.edge_ids) - known_edges)
    checks.append(
        _check(
            "oracle_edge_references_exist",
            not unknown_edges,
            "unknown_reference",
            str(unknown_edges),
        )
    )
    missing_evidence = sorted(
        (set(result.component_ids) - set(spec.component_ids))
        | (set(result.edge_ids) - set(spec.edge_ids))
    )
    checks.append(
        _check(
            "oracle_evidence_declared",
            not missing_evidence,
            "unknown_reference",
            str(missing_evidence),
        )
    )

    if spec.program == "reachable_process":
        arguments = spec.arguments
        source = str(arguments.get("source_id", ""))
        target = str(arguments.get("target_id", ""))
        path_result = enumerate_process_paths_bounded(graph, source, target, max_paths=2)
        paths = path_result.routes
        checks.append(
            _check(
                "path_question_unambiguous",
                (len(paths) <= 1 and path_result.complete) or spec.answer_type.value == "boolean",
                "ambiguous_question",
                f"bounded_paths={len(paths)}",
            )
        )

    checks.append(
        _check(
            "answer_type_declared",
            spec.answer_type.value in {"boolean", "integer", "tag", "tag_sequence"}
            and len(spec.accepted_answers) >= 1,
            "oracle_mismatch",
        )
    )
    checks.append(
        _check(
            "solution_grounded",
            bool(spec.solution.strip()) and not spec.solution.lower().startswith("i think"),
            "oracle_mismatch",
        )
    )
    return ValidationReport(layer="oracle", checks=tuple(checks))


def validate_task(
    task: dict[str, Any],
    *,
    spec: QuestionSpec,
    image_ref: str,
    seen_fingerprints: set[str] | None = None,
) -> ValidationReport:
    """Layer D: task integrity and leakage control."""
    checks: list[CheckResult] = []
    question = str(task.get("question", ""))
    checks.append(_check("question_nonempty", bool(question.strip()), "ambiguous_question"))

    basename = image_ref.rsplit("/", 1)[-1].lower()
    leak_in_name = False
    if spec.answer_type.value == "tag":
        answer_text = str(spec.answer).strip().lower()
        token = answer_text.replace("-", "")
        leak_in_name = len(answer_text) >= 4 and (
            answer_text in basename or token in basename.replace("-", "")
        )
    checks.append(_check("no_answer_in_filename", not leak_in_name, "answer_leakage", image_ref))

    forbidden = ("oracle", "solution", "reference answer", "ground truth", "task_id")
    leak_in_question = [token for token in forbidden if token in question.lower()]
    checks.append(
        _check(
            "no_metadata_in_question",
            not leak_in_question,
            "answer_leakage",
            str(leak_in_question),
        )
    )

    if spec.answer_type.value == "boolean":
        lowered = question.lower()
        leading_phrases = (
            "yes or no",
            "yes/no",
            "answer yes",
            "answer no",
            "reply yes",
            "reply no",
        )
        leading = [phrase for phrase in leading_phrases if phrase in lowered]
        checks.append(
            _check(
                "boolean_question_not_leading",
                not leading,
                "ambiguous_question",
                str(leading),
            )
        )
    else:
        checks.append(CheckResult(name="boolean_question_not_leading", status=CheckStatus.SKIPPED))

    fingerprint = f"{task.get('diagram_id')}|{spec.program}|{question}"
    duplicate = seen_fingerprints is not None and fingerprint in seen_fingerprints
    checks.append(_check("not_near_duplicate", not duplicate, "near_duplicate", fingerprint))
    if seen_fingerprints is not None:
        seen_fingerprints.add(fingerprint)

    return ValidationReport(layer="task", checks=tuple(checks))

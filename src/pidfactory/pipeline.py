"""Shared render + validation pipeline used by generation and pair builders."""

from __future__ import annotations

from dataclasses import dataclass

from pidfactory.canonical import sha256_hex
from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.framing import ViewBox, compute_content_view_box
from pidfactory.layout.geometry import CrossingPoint, GeometryIR, Segment
from pidfactory.layout.quality import VisualQualityReport, audit_svg_geometry
from pidfactory.layout.routing import build_geometry, reconcile_crossing_declarations
from pidfactory.oracle import QuestionSpec
from pidfactory.raster_audit import audit_raster_text_routes
from pidfactory.render import RenderProfile, render_png, render_svg
from pidfactory.validate import (
    CheckResult,
    CheckStatus,
    ValidationReport,
    validate_geometry,
    validate_graph,
    validate_image,
    validate_oracle,
)


@dataclass(frozen=True)
class RenderArtifacts:
    """All rendered artifacts for one graph/layout combination."""

    graph: DiagramGraph
    geometry: GeometryIR
    svg_text: str
    svg_hash: str
    png_bytes: bytes
    png_hash: str
    render_profile: RenderProfile = "benchmark_clean"
    debug_overlays: bool = False
    view_box: ViewBox | None = None


def prepare_graph_geometry(
    graph: DiagramGraph,
    *,
    svg_width: int,
    svg_height: int,
    font_size: int,
    layout_key: str | None = None,
) -> tuple[DiagramGraph, str]:
    """Reconcile crossing markers with the layout before question generation.

    The returned graph is safe to pass to both :func:`generate_question` and
    :func:`render_graph`; its semantic hash is unchanged because crossing ids
    and layout keys live in layout metadata only. ``layout_key`` selects one of
    the finite deterministic alternatives without changing process topology.
    """
    if layout_key is not None and layout_key != graph.layout_key:
        graph = graph.model_copy(update={"layout_key": layout_key})
    raw = graph.metadata.get("crossing_ids", [])
    intended = graph.metadata.get("intended_crossing_count")
    if not isinstance(intended, int) or intended < 0:
        declared = (
            len([item for item in raw if isinstance(item, str)]) if isinstance(raw, list) else 0
        )
        graph = graph.model_copy(
            update={"metadata": {**graph.metadata, "intended_crossing_count": declared}}
        )
    probe = build_geometry(
        graph,
        svg_width=svg_width,
        svg_height=svg_height,
        font_size=font_size,
        layout_key=graph.layout_key,
    )
    return reconcile_crossing_declarations(graph, probe)


def render_graph(
    graph: DiagramGraph,
    *,
    svg_width: int,
    svg_height: int,
    font_size: int,
    png_width: int,
    png_height: int,
    profile: RenderProfile = "benchmark_clean",
    debug_overlays: bool = False,
    view_box: ViewBox | None = None,
    label_clearance_states: tuple[tuple[DiagramGraph, tuple[Segment, ...]], ...] = (),
    label_clearance_crossings: tuple[CrossingPoint, ...] = (),
) -> RenderArtifacts:
    """Build geometry, SVG and PNG for one graph."""
    geometry = build_geometry(
        graph,
        svg_width=svg_width,
        svg_height=svg_height,
        font_size=font_size,
        layout_key=graph.layout_key,
        label_clearance_states=label_clearance_states,
        label_clearance_crossings=label_clearance_crossings,
    )
    frame = view_box or compute_content_view_box(
        geometry, png_width=png_width, png_height=png_height
    )
    svg_text = render_svg(
        graph,
        geometry,
        svg_width=svg_width,
        svg_height=svg_height,
        font_size=font_size,
        profile=profile,
        debug_overlays=debug_overlays,
        view_box=frame,
        png_width=png_width,
        png_height=png_height,
    )
    png_bytes = render_png(svg_text, width=png_width, height=png_height)
    return RenderArtifacts(
        graph=graph,
        geometry=geometry,
        svg_text=svg_text,
        svg_hash=sha256_hex(svg_text.encode("utf-8")),
        png_bytes=png_bytes,
        png_hash=sha256_hex(png_bytes),
        render_profile=profile,
        debug_overlays=debug_overlays,
        view_box=frame,
    )


def audit_artifact_quality(
    artifacts: RenderArtifacts,
    *,
    png_width: int,
    png_height: int,
    font_size: int,
    svg_ref: str,
) -> VisualQualityReport:
    """Classify visual violations in the exact saved SVG bytes."""
    return audit_svg_geometry(
        artifacts.svg_text,
        artifacts.graph,
        artifacts.geometry,
        diagram_id=artifacts.graph.id,
        svg_ref=svg_ref,
        png_width=png_width,
        png_height=png_height,
        font_size=font_size,
        render_profile=artifacts.render_profile,
    )


def _raster_report(
    artifacts: RenderArtifacts,
    *,
    png_width: int,
    png_height: int,
    font_size: int,
) -> ValidationReport:
    """Reject text/route ink collisions at the exact delivered PNG resolution."""
    raster = audit_raster_text_routes(
        artifacts.svg_text,
        artifacts.graph,
        artifacts.geometry,
        diagram_id=artifacts.graph.id,
        png_width=png_width,
        png_height=png_height,
        font_size=font_size,
    )
    check = CheckResult(
        name="raster_text_route_clear",
        status=CheckStatus.PASSED if raster.ok else CheckStatus.FAILED,
        code="" if raster.ok else "raster_text_route_collision",
        detail=(
            f"overlap_pixels={raster.overlap_pixels};labels="
            + ",".join(item.text for item in raster.collisions)
        ),
    )
    return ValidationReport(layer="raster", checks=(check,))


def validate_artifacts(
    artifacts: RenderArtifacts,
    spec: QuestionSpec,
    *,
    png_width: int,
    png_height: int,
    font_size: int = 14,
    svg_ref: str = "",
    quality: VisualQualityReport | None = None,
) -> dict[str, ValidationReport]:
    """Run graph, oracle, geometry, image and visual-quality validation."""
    quality_report = quality or audit_artifact_quality(
        artifacts,
        png_width=png_width,
        png_height=png_height,
        font_size=font_size,
        svg_ref=svg_ref or f"diagrams/{artifacts.graph.id}.svg",
    )
    fatal_codes = sorted(
        {item.code for item in quality_report.violations if item.severity.value == "fatal"}
    )
    visual_checks = (
        CheckResult(
            name="visual_quality_fatal_free",
            status=CheckStatus.PASSED if quality_report.ok else CheckStatus.FAILED,
            detail=(
                f"fatal={quality_report.classified_fatal_count} "
                f"raw_box_contacts={quality_report.raw_box_segment_contacts} "
                f"authorized={quality_report.authorized_port_contacts}"
            ),
            code=""
            if quality_report.ok
            else (fatal_codes[0] if fatal_codes else "visual_quality_violation"),
        ),
        CheckResult(
            name="visual_quality_report_complete",
            status=(
                CheckStatus.PASSED
                if quality_report.diagram_id == artifacts.graph.id
                and quality_report.png_width == png_width
                and quality_report.png_height == png_height
                else CheckStatus.FAILED
            ),
            code=""
            if quality_report.diagram_id == artifacts.graph.id
            else "visual_quality_report_invalid",
        ),
    )
    return {
        "graph": validate_graph(artifacts.graph, spec=spec),
        "oracle": validate_oracle(artifacts.graph, spec),
        "geometry": validate_geometry(artifacts.graph, artifacts.geometry, artifacts.svg_text),
        "image": validate_image(
            artifacts.png_bytes,
            width=png_width,
            height=png_height,
            geometry=artifacts.geometry,
            view_box=artifacts.view_box,
            edge_kinds={connection.kind for connection in artifacts.graph.connections},
        ),
        "visual_quality": ValidationReport(layer="visual_quality", checks=visual_checks),
        "raster": _raster_report(
            artifacts, png_width=png_width, png_height=png_height, font_size=font_size
        ),
    }

"""Serialized benchmark task construction shared by generation and pair builders."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pidfactory.canonical import canonical_hash
from pidfactory.capabilities import capability_ids_for_task
from pidfactory.config import GENERATOR_VERSION
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.framing import ViewBox, compute_content_view_box
from pidfactory.layout.geometry import GeometryIR
from pidfactory.oracle import QUESTION_TEMPLATE_VERSION, QuestionSpec


class BenchmarkTask(BaseModel):
    """One JSONL benchmark record. Oracle data is stored but never sent to a model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "1.0"
    task_id: str
    diagram_id: str
    image_ref: str
    question: str
    answer: bool | int | str
    answer_type: str
    accepted_answers: list[bool | int | str]
    solution: str
    question_family: str
    capability_ids: list[str] = Field(default_factory=list)
    primary_capability_id: str | None = None
    secondary_capability_ids: list[str] = Field(default_factory=list)
    difficulty: dict[str, int] = Field(default_factory=dict)
    oracle: dict[str, Any] = Field(default_factory=dict)
    visual_evidence: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    pair_id: str | None = None
    pair_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def semantic_hash(self) -> str:
        """Hash image-independent question/answer/graph content only."""
        return canonical_hash(
            {
                "graph_hash": self.provenance.get("graph_hash"),
                "question_family": self.question_family,
                "question": self.question,
                "answer": self.answer,
                "answer_type": self.answer_type,
                "program": self.oracle.get("program"),
                "arguments": self.oracle.get("arguments"),
            }
        )


def _image_regions(
    geometry: GeometryIR,
    spec: QuestionSpec,
    *,
    png_width: int,
    png_height: int,
    view_box: ViewBox | None = None,
) -> list[dict[str, Any]]:
    frame = view_box or compute_content_view_box(
        geometry, png_width=png_width, png_height=png_height
    )
    scale_x = png_width / frame.width
    scale_y = png_height / frame.height

    def pixel(point_x: float, point_y: float) -> tuple[float, float]:
        return ((point_x - frame.x) * scale_x, (point_y - frame.y) * scale_y)

    regions: list[dict[str, Any]] = []
    for owner_id in sorted(set(spec.component_ids)):
        box = geometry.component_boxes.get(owner_id)
        if box is None:
            continue
        left, top = pixel(box.x, box.y)
        regions.append(
            {
                "owner_id": owner_id,
                "box": [
                    round(left, 2),
                    round(top, 2),
                    round(box.width * scale_x, 2),
                    round(box.height * scale_y, 2),
                ],
            }
        )
    # Junction-based questions have no component box. Their visual evidence is
    # the marker itself (filled dot or neutral crossing X), so declare a small
    # region around that marker. This keeps the no-image shortcut screen honest
    # without changing the semantic hash of the task.
    marker_ids = [
        value
        for key in ("junction_id", "marker_id")
        if isinstance((value := spec.arguments.get(key)), str)
    ]
    points: dict[str, Any] = {
        **geometry.junction_points,
        **{crossing.id: crossing.point for crossing in geometry.crossings},
    }
    for owner_id in sorted(set(marker_ids)):
        point = points.get(owner_id)
        if point is None:
            continue
        half_width = 12.0 * scale_x
        half_height = 12.0 * scale_y
        left, top = pixel(point.x - 12.0, point.y - 12.0)
        regions.append(
            {
                "owner_id": owner_id,
                "box": [
                    round(left, 2),
                    round(top, 2),
                    round(2 * half_width, 2),
                    round(2 * half_height, 2),
                ],
            }
        )
    return regions


def build_task(
    *,
    graph: DiagramGraph,
    spec: QuestionSpec,
    geometry: GeometryIR,
    image_ref: str,
    svg_hash: str,
    png_hash: str,
    seed: int,
    png_width: int,
    png_height: int,
    validation_status: str = "passed",
    validation_layers: list[str] | None = None,
    render_profile: str = "benchmark_clean",
    pair_id: str | None = None,
    pair_type: str | None = None,
    task_id_suffix: str = "",
    rewrite_history: list[dict[str, object]] | None = None,
    complexity: dict[str, object] | None = None,
    view_box: ViewBox | None = None,
    requested_capability: str | None = None,
) -> BenchmarkTask:
    """Build a canonical task record from validated artifacts."""
    base_key = f"{graph.id}|{spec.family.value}|{spec.program}|{spec.prompt}|{spec.answer}"
    task_id = f"t-{canonical_hash(base_key)[:16]}"
    if task_id_suffix:
        task_id = f"{task_id}-{task_id_suffix}"
    path = image_ref.replace("\\", "/")
    diagram_id = path.rsplit("/", 1)[-1].removesuffix(".png")
    frame = view_box or compute_content_view_box(
        geometry, png_width=png_width, png_height=png_height
    )
    capability_ids = list(capability_ids_for_task(spec.family, spec.program))
    if requested_capability is not None:
        capability_ids = [
            requested_capability,
            *[value for value in capability_ids if value != requested_capability],
        ]
    if pair_type == "layout_invariant" and "layout_invariance" not in capability_ids:
        capability_ids.append("layout_invariance")
    if pair_type == "topology_counterfactual" and "counterfactual_reasoning" not in capability_ids:
        capability_ids.append("counterfactual_reasoning")
    return BenchmarkTask(
        task_id=task_id,
        diagram_id=diagram_id,
        image_ref=path,
        question=spec.prompt,
        answer=spec.answer,
        answer_type=spec.answer_type.value,
        accepted_answers=list(spec.accepted_answers),
        solution=spec.solution,
        question_family=spec.family.value,
        capability_ids=capability_ids,
        primary_capability_id=capability_ids[0] if capability_ids else None,
        secondary_capability_ids=capability_ids[1:],
        difficulty=dict(spec.difficulty),
        oracle=spec.grounding_dict(),
        visual_evidence={
            "component_ids": list(spec.component_ids),
            "edge_ids": list(spec.edge_ids),
            "image_regions": _image_regions(
                geometry, spec, png_width=png_width, png_height=png_height, view_box=frame
            ),
        },
        validation={
            "status": validation_status,
            "layers": validation_layers or ["graph", "geometry", "image", "oracle", "task"],
        },
        provenance={
            "seed": seed,
            "generator_version": GENERATOR_VERSION,
            "question_template_version": QUESTION_TEMPLATE_VERSION,
            "graph_hash": semantic_graph_hash(graph),
            "svg_hash": svg_hash,
            "png_hash": png_hash,
            "layout_key": graph.layout_key,
            "profile": graph.profile,
            "image_profile": render_profile,
            "legend_version": graph.legend_version,
            "view_box": list(frame.as_tuple()),
            "pattern_id": graph.pattern_id.value,
            "rule_profile": graph.metadata.get("rule_profile", ""),
            "rewrite_history": rewrite_history or [],
            "complexity": complexity or {},
            **(
                {"generation_contract": graph.metadata["generation_contract"]}
                if isinstance(graph.metadata.get("generation_contract"), dict)
                else {}
            ),
            **(
                {"requested_capability": requested_capability}
                if requested_capability is not None
                else {}
            ),
        },
        pair_id=pair_id,
        pair_type=pair_type,
    )

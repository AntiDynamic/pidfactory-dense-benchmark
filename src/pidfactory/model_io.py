"""Minimal, answer-key-free model request and response contracts."""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from PIL import Image

from pidfactory.errors import ValidationError
from pidfactory.task_schema import BenchmarkTask


class InputCondition(StrEnum):
    """Versioned evidence supplied to a model for a benchmark question."""

    IMAGE_QUESTION = "image_question"
    QUESTION_ONLY = "question_only"
    GRAPH_QUESTION = "graph_question"


INPUT_CONDITION_CONTRACT_VERSION = "m19_input_condition_v1"


@dataclass(frozen=True)
class ModelFacingRequest:
    """Only the diagram bytes, question, response schema, and sampling settings."""

    image_bytes: bytes | None
    question: str
    response_schema: dict[str, Any]
    generation_settings: dict[str, Any]
    input_condition: InputCondition = InputCondition.IMAGE_QUESTION
    prompt_version: str = "m19_local_v1"
    graph_evidence: str | None = None

    def __post_init__(self) -> None:
        if self.input_condition == InputCondition.IMAGE_QUESTION:
            if not self.image_bytes or self.graph_evidence is not None:
                raise ValueError("image_question requires image bytes and excludes graph evidence")
        elif self.input_condition == InputCondition.QUESTION_ONLY:
            if self.image_bytes is not None or self.graph_evidence is not None:
                raise ValueError("question_only must not contain image or graph evidence")
        elif self.input_condition == InputCondition.GRAPH_QUESTION and (
            self.image_bytes is not None or not self.graph_evidence
        ):
            raise ValueError("graph_question requires graph evidence and excludes image bytes")


@dataclass(frozen=True)
class ProviderResponse:
    """Normalized inference result; reasoning traces are intentionally omitted."""

    raw_response: str
    parsed_answer: object | None
    status: str
    model: str
    latency_ms: int = 0
    token_usage: dict[str, int] | None = None
    estimated_cost_usd: float = 0.0
    performance: dict[str, Any] | None = None


class ModelProvider(Protocol):
    """Provider-neutral boundary for real models; no benchmark task is accepted."""

    label: str
    model: str

    @property
    def metadata(self) -> dict[str, Any]: ...

    def answer(self, request: ModelFacingRequest, *, index: int) -> ProviderResponse: ...


def answer_response_schema(answer_type: str) -> dict[str, Any]:
    """Return a constrained JSON schema for one supported scalar answer."""
    answer_schema: dict[str, str]
    if answer_type == "boolean":
        answer_schema = {"type": "boolean"}
    elif answer_type == "integer":
        answer_schema = {"type": "integer"}
    elif answer_type == "tag" or answer_type == "tag_sequence":
        answer_schema = {"type": "string"}
    else:
        raise ValidationError(
            "answer_type_unsupported",
            "Supported answers are boolean, integer, tag, and tag_sequence.",
        )
    return {
        "type": "object",
        "properties": {
            "answer": {"anyOf": [answer_schema, {"const": "ABSTAIN"}]},
            "confidence": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        },
        "required": ["answer", "confidence"],
        "additionalProperties": False,
    }


def model_request_for_task(
    task: BenchmarkTask,
    *,
    run_dir: Path,
    generation_settings: dict[str, Any],
    input_condition: InputCondition = InputCondition.IMAGE_QUESTION,
    prompt_version: str = "m19_local_v1",
) -> ModelFacingRequest:
    """Validate and strip a benchmark task down to its safe model-facing inputs."""
    if task.validation.get("status") != "passed":
        raise ValidationError("task_not_validated", "Local inference requires a validated task.")
    root = run_dir.resolve(strict=True)
    image_path = (root / task.image_ref).resolve(strict=True)
    try:
        image_path.relative_to(root)
    except ValueError as exc:
        raise ValidationError(
            "image_path_outside_run", "Task image reference resolves outside the run directory."
        ) from exc
    source_image_bytes = image_path.read_bytes()
    actual_hash = hashlib.sha256(source_image_bytes).hexdigest()
    expected_hash = str(task.provenance.get("png_hash", ""))
    if not expected_hash or actual_hash != expected_hash:
        raise ValidationError(
            "image_hash_mismatch",
            "Task image bytes do not match the validated PNG hash.",
            {"task_id": task.task_id, "expected": expected_hash, "actual": actual_hash},
        )
    try:
        with Image.open(io.BytesIO(source_image_bytes)) as image:
            image.verify()
            if image.format != "PNG":
                raise ValueError("image is not PNG")
    except (OSError, ValueError) as exc:
        raise ValidationError(
            "invalid_model_image", "Validated task image could not be decoded as PNG."
        ) from exc
    graph_evidence = None
    if input_condition == InputCondition.GRAPH_QUESTION:
        graph_path = root / "graphs" / f"{task.diagram_id}.json"
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        graph_evidence = neutral_graph_evidence(graph)
    return ModelFacingRequest(
        image_bytes=(
            source_image_bytes if input_condition == InputCondition.IMAGE_QUESTION else None
        ),
        question=task.question,
        response_schema=answer_response_schema(task.answer_type),
        generation_settings=dict(generation_settings),
        input_condition=input_condition,
        prompt_version=prompt_version,
        graph_evidence=graph_evidence,
    )


def neutral_graph_evidence(graph: dict[str, Any]) -> str:
    """Serialize only visible component, port, junction, and connection facts."""
    components = sorted(
        (
            {
                "tag": str(component["tag"]),
                "type": str(component["type"]),
                "ports": sorted({str(port["role"]) for port in component.get("ports", [])}),
            }
            for component in graph.get("components", [])
        ),
        key=lambda item: str(item["tag"]),
    )
    junctions = sorted(
        (
            {"tag": str(junction["tag"]), "kind": str(junction["kind"])}
            for junction in graph.get("junctions", [])
        ),
        key=lambda item: str(item["tag"]),
    )
    component_by_port = {
        str(port["id"]): (str(component["tag"]), str(port["role"]))
        for component in graph.get("components", [])
        for port in component.get("ports", [])
    }
    junction_by_id = {
        str(junction["id"]): str(junction["tag"]) for junction in graph.get("junctions", [])
    }

    def endpoint(value: dict[str, str]) -> str:
        if value["kind"] == "junction":
            return f"junction:{junction_by_id.get(value['id'], 'unknown')}"
        owner, role = component_by_port.get(value["id"], ("unknown", "unknown"))
        return f"{owner}.{role}"

    connections = sorted(
        (
            {
                "kind": str(edge["kind"]),
                "from": endpoint(edge["source"]),
                "to": endpoint(edge["target"]),
                "design_direction": bool(edge.get("design_direction", True)),
            }
            for edge in graph.get("connections", [])
        ),
        key=lambda item: (item["kind"], item["from"], item["to"]),
    )
    return json.dumps(
        {"components": components, "junctions": junctions, "connections": connections},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def image_input_evidence(
    task: BenchmarkTask,
    *,
    run_dir: Path,
    prompt: str,
    generation_settings: dict[str, Any],
    input_condition: InputCondition = InputCondition.IMAGE_QUESTION,
    prompt_version: str = "m19_local_v1",
) -> dict[str, Any]:
    """Return reproducibility metadata without adding it to the model request."""
    request = model_request_for_task(
        task,
        run_dir=run_dir,
        generation_settings={},
        input_condition=input_condition,
        prompt_version=prompt_version,
    )
    image_path = run_dir / task.image_ref
    source_bytes = image_path.read_bytes()
    with Image.open(io.BytesIO(source_bytes)) as image:
        width, height = image.size
    model_input_hash = hashlib.sha256(
        json.dumps(
            {
                "condition": input_condition.value,
                "question": task.question,
                "prompt": prompt,
                "schema": answer_response_schema(task.answer_type),
                "settings": generation_settings,
                "image_sha256": hashlib.sha256(request.image_bytes).hexdigest()
                if request.image_bytes is not None
                else None,
                "graph_evidence": request.graph_evidence,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return {
        "task_id": task.task_id,
        "question_family": task.question_family,
        "answer_type": task.answer_type,
        "question": task.question,
        "input_condition": input_condition.value,
        "input_condition_contract_version": INPUT_CONDITION_CONTRACT_VERSION,
        "prompt_version": prompt_version,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "response_schema_sha256": hashlib.sha256(
            json.dumps(
                answer_response_schema(task.answer_type), sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest(),
        "generation_settings": dict(generation_settings),
        "source_image_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "model_image_sha256": hashlib.sha256(request.image_bytes).hexdigest()
        if request.image_bytes is not None
        else None,
        "graph_evidence_sha256": hashlib.sha256(request.graph_evidence.encode()).hexdigest()
        if request.graph_evidence is not None
        else None,
        "model_input_sha256": model_input_hash,
        "image_width": width,
        "image_height": height,
    }

"""Local VLM input isolation and response parsing regressions."""

from __future__ import annotations

import base64
import json
import random
import sys
from dataclasses import fields
from pathlib import Path

import pytest
from tests.conftest import RenderedCase

from pidfactory.domain.schema import PatternId
from pidfactory.errors import ProviderError
from pidfactory.evaluate import EvaluationResult, ScoreState, evaluate_tasks, score_response
from pidfactory.local_vlm import (
    MATCHED_PROMPT_VERSION,
    LocalLlamaServerAdapter,
    _gpu_backend_evidence,
    build_chat_payload,
    parse_local_response,
)
from pidfactory.model_io import (
    InputCondition,
    ModelFacingRequest,
    ProviderResponse,
    neutral_graph_evidence,
)
from pidfactory.oracle import QUESTION_TEMPLATE_VERSION, make_crossing
from pidfactory.task_schema import build_task


def _task(case: RenderedCase):
    return build_task(
        graph=case.graph,
        spec=case.spec,
        geometry=case.artifacts.geometry,
        image_ref=f"diagrams/{case.graph.id}.png",
        svg_hash=case.artifacts.svg_hash,
        png_hash=case.artifacts.png_hash,
        seed=42,
        png_width=1600,
        png_height=1000,
    )


def test_model_request_contract_has_only_permitted_fields() -> None:
    assert {field.name for field in fields(ModelFacingRequest)} == {
        "image_bytes",
        "question",
        "response_schema",
        "generation_settings",
        "input_condition",
        "prompt_version",
        "graph_evidence",
    }


def test_local_payload_contains_only_safe_image_question_schema_and_settings() -> None:
    image = b"synthetic-png-payload"
    request = ModelFacingRequest(
        image_bytes=image,
        question="Does this route reach the outlet?",
        response_schema={"type": "object", "properties": {"answer": {"type": "boolean"}}},
        generation_settings={"temperature": 0.0, "seed": 42, "max_tokens": 96},
    )
    payload = build_chat_payload(request, model="local-vlm")
    encoded = json.dumps(payload)
    assert base64.b64encode(image).decode("ascii") in encoded
    assert "Does this route reach the outlet?" in encoded
    assert "answer" in payload["response_format"]["json_schema"]["schema"]["properties"]
    assert "oracle" not in encoded and "answer_key" not in encoded
    assert "task_id" not in encoded and "graph" not in encoded


def test_question_only_payload_has_no_image_and_matched_prompt_does_not_force_abstention() -> None:
    request = ModelFacingRequest(
        image_bytes=None,
        question="How many vessels are drawn?",
        response_schema={"type": "object", "properties": {"answer": {"type": "integer"}}},
        generation_settings={"temperature": 0.0, "seed": 42, "max_tokens": 96},
        input_condition=InputCondition.QUESTION_ONLY,
        prompt_version=MATCHED_PROMPT_VERSION,
    )
    payload = build_chat_payload(request, model="local-vlm")
    content = payload["messages"][0]["content"]
    assert [part["type"] for part in content] == ["text"]
    prompt = content[0]["text"]
    assert "How many vessels are drawn?" in prompt
    assert "because no image" not in prompt.casefold()
    assert "ABSTAIN" in prompt


def test_neutral_graph_evidence_excludes_hidden_metadata_and_oracle() -> None:
    graph = {
        "id": "private-graph-id",
        "pattern_id": "secret-pattern",
        "metadata": {"oracle_answer": "false"},
        "assumptions": ["secret assumption"],
        "components": [
            {
                "id": "c1",
                "tag": "P-1",
                "type": "pump",
                "ports": [{"id": "p1", "role": "process_out"}],
            },
            {
                "id": "c2",
                "tag": "V-1",
                "type": "vessel",
                "ports": [{"id": "p2", "role": "process_in"}],
            },
        ],
        "junctions": [],
        "connections": [
            {
                "id": "e1",
                "kind": "process_pipe",
                "source": {"kind": "port", "id": "p1"},
                "target": {"kind": "port", "id": "p2"},
                "design_direction": True,
            }
        ],
    }
    evidence = neutral_graph_evidence(graph)
    assert "P-1" in evidence and "process_pipe" in evidence
    assert "private-graph-id" not in evidence
    assert "secret-pattern" not in evidence
    assert "oracle_answer" not in evidence and "secret assumption" not in evidence


def test_crossing_question_does_not_reveal_marker_state(make_rendered_case) -> None:
    graph = make_rendered_case(PatternId.CROSSING, 42, 0).graph
    spec = make_crossing(graph, random.Random(42))
    assert spec is not None
    assert "filled-dot" not in spec.prompt.casefold()
    assert QUESTION_TEMPLATE_VERSION == "m19_3_neutral_crossing_v2"


@pytest.mark.parametrize(
    ("raw", "answer", "status"),
    [
        ('{"answer": true, "confidence": null}', True, "ok"),
        ('{"answer": 7, "confidence": null}', 7, "ok"),
        ('{"answer": "PT-101", "confidence": null}', "PT-101", "ok"),
        ('{"answer": "ABSTAIN", "confidence": null}', None, "abstain"),
        ("The label says ABSTAIN but I cannot format JSON", None, "ok"),
        ('{"note": "ABSTAIN", "confidence": null}', None, "ok"),
    ],
)
def test_local_response_parser_is_typed_and_abstains_only_explicitly(
    raw: str, answer: object | None, status: str
) -> None:
    assert parse_local_response(raw) == (answer, status)


@pytest.mark.parametrize(
    ("condition", "prompt_version"),
    [
        (InputCondition.IMAGE_QUESTION, "m19_local_v1"),
        (InputCondition.QUESTION_ONLY, MATCHED_PROMPT_VERSION),
    ],
)
def test_local_inference_passes_only_condition_inputs_to_adapter(
    make_rendered_case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: InputCondition,
    prompt_version: str,
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    task = _task(case)
    image_path = tmp_path / task.image_ref
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(case.artifacts.png_bytes)
    model_path = tmp_path / "weights.gguf"
    projector_path = tmp_path / "projector.gguf"
    model_path.write_bytes(b"test model placeholder")
    projector_path.write_bytes(b"test projector placeholder")
    adapter = LocalLlamaServerAdapter(
        executable=sys.executable,
        model_path=model_path,
        mmproj_path=projector_path,
        log_path=tmp_path / "server.log",
        model_name="test/model",
        model_revision="test-revision",
        model_license="test-license",
        weight_quantization="test-q4",
        projector_quantization="test-q8",
        input_condition=condition,
        prompt_version=prompt_version,
    )
    observed: list[ModelFacingRequest] = []

    def fake_answer(
        self: LocalLlamaServerAdapter, request: ModelFacingRequest, *, index: int
    ) -> ProviderResponse:
        del self, index
        observed.append(request)
        return ProviderResponse(
            raw_response='{"answer":"ABSTAIN","confidence":null}',
            parsed_answer=None,
            status="abstain",
            model="test-local-vlm",
        )

    monkeypatch.setattr(LocalLlamaServerAdapter, "answer", fake_answer)
    result: EvaluationResult = evaluate_tasks(
        [task],
        out_dir=tmp_path / "evaluation",
        adapter=adapter,
        run_dir=tmp_path,
        include_pairs=False,
    )
    assert len(observed) == 1
    request = observed[0]
    assert request.image_bytes == (
        case.artifacts.png_bytes if condition == InputCondition.IMAGE_QUESTION else None
    )
    assert request.input_condition == condition
    assert request.question == task.question
    assert not hasattr(request, "answer")
    assert not hasattr(request, "oracle")
    assert not hasattr(request, "graph")
    assert result.metrics["label"] == "LOCAL"
    assert result.metrics["real_models_evaluated"] == 1
    assert result.metrics["provider_metadata"]["model_revision"] == "test-revision"
    assert result.records[0]["state"] == ScoreState.ABSTAIN.value
    assert result.metrics["denominators"]["attempted"] == 1
    assert result.metrics["denominators"]["scored"] == 0
    assert result.metrics["accuracy_attempted"] == 0
    frozen = json.loads((tmp_path / "evaluation" / "frozen_inputs.json").read_text())
    assert frozen["items"][0]["source_image_sha256"] == task.provenance["png_hash"]
    assert frozen["items"][0]["model_image_sha256"] == (
        task.provenance["png_hash"] if condition == InputCondition.IMAGE_QUESTION else None
    )
    assert frozen["input_condition"] == condition.value


def test_local_evaluation_persists_and_resumes_without_repeating_completed_requests(
    make_rendered_case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [make_rendered_case(PatternId.TRANSFER, 42, index) for index in (0, 1)]
    tasks = [_task(case) for case in cases]
    run_dir = tmp_path / "run"
    for task, case in zip(tasks, cases, strict=True):
        image_path = run_dir / task.image_ref
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(case.artifacts.png_bytes)
    model_path = tmp_path / "weights.gguf"
    projector_path = tmp_path / "projector.gguf"
    model_path.write_bytes(b"test model placeholder")
    projector_path.write_bytes(b"test projector placeholder")
    adapter = LocalLlamaServerAdapter(
        executable=sys.executable,
        model_path=model_path,
        mmproj_path=projector_path,
        log_path=tmp_path / "server.log",
        model_name="test/model",
        model_revision="test-revision",
        model_license="test-license",
        weight_quantization="test-q4",
        projector_quantization="test-q8",
    )
    calls: list[int] = []

    def interrupted_answer(
        self: LocalLlamaServerAdapter, request: ModelFacingRequest, *, index: int
    ) -> ProviderResponse:
        del self, request
        calls.append(index)
        if index == 1 and calls.count(index) == 1:
            raise RuntimeError("simulated interruption")
        return ProviderResponse(
            raw_response='{"answer":"ABSTAIN","confidence":null}',
            parsed_answer=None,
            status="abstain",
            model="test-local-vlm",
        )

    monkeypatch.setattr(LocalLlamaServerAdapter, "answer", interrupted_answer)
    output = tmp_path / "evaluation"
    with pytest.raises(RuntimeError, match="simulated interruption"):
        evaluate_tasks(
            tasks,
            out_dir=output,
            adapter=adapter,
            run_dir=run_dir,
            include_pairs=False,
        )
    partial = (output / "responses.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(partial) == 1
    assert json.loads(partial[0])["task_id"] == tasks[0].task_id

    result = evaluate_tasks(
        tasks,
        out_dir=output,
        adapter=adapter,
        run_dir=run_dir,
        include_pairs=False,
        resume=True,
    )
    assert calls == [0, 1, 1]
    assert len(result.records) == 2
    assert all(record["state"] == ScoreState.ABSTAIN.value for record in result.records)
    adapter.batch_size = 512
    with pytest.raises(ProviderError) as mismatch:
        evaluate_tasks(
            tasks,
            out_dir=output,
            adapter=adapter,
            run_dir=run_dir,
            include_pairs=False,
            resume=True,
        )
    assert mismatch.value.code == "resume_fingerprint_mismatch"


def test_resume_can_retry_only_saved_request_errors(
    make_rendered_case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [make_rendered_case(PatternId.TRANSFER, 43, index) for index in (0, 1)]
    tasks = [_task(case) for case in cases]
    run_dir = tmp_path / "run"
    for task, case in zip(tasks, cases, strict=True):
        image_path = run_dir / task.image_ref
        image_path.parent.mkdir(parents=True, exist_ok=True)
        image_path.write_bytes(case.artifacts.png_bytes)
    model_path = tmp_path / "weights.gguf"
    projector_path = tmp_path / "projector.gguf"
    model_path.write_bytes(b"test model placeholder")
    projector_path.write_bytes(b"test projector placeholder")
    adapter = LocalLlamaServerAdapter(
        executable=sys.executable,
        model_path=model_path,
        mmproj_path=projector_path,
        log_path=tmp_path / "server.log",
        model_name="test/model",
        model_revision="test-revision",
        model_license="test-license",
        weight_quantization="test-q4",
        projector_quantization="test-q8",
    )
    calls: list[int] = []

    def answer_with_one_transient_error(
        self: LocalLlamaServerAdapter, request: ModelFacingRequest, *, index: int
    ) -> ProviderResponse:
        del self, request
        calls.append(index)
        if index == 0 and calls.count(index) == 1:
            return ProviderResponse(
                raw_response='{"error":"transient"}',
                parsed_answer=None,
                status="error",
                model="test-local-vlm",
            )
        return ProviderResponse(
            raw_response='{"answer":"ABSTAIN","confidence":null}',
            parsed_answer=None,
            status="abstain",
            model="test-local-vlm",
        )

    monkeypatch.setattr(LocalLlamaServerAdapter, "answer", answer_with_one_transient_error)
    output = tmp_path / "evaluation"
    initial = evaluate_tasks(
        tasks,
        out_dir=output,
        adapter=adapter,
        run_dir=run_dir,
        include_pairs=False,
    )
    assert [item["state"] for item in initial.records] == [
        ScoreState.REQUEST_ERROR.value,
        ScoreState.ABSTAIN.value,
    ]
    final = evaluate_tasks(
        tasks,
        out_dir=output,
        adapter=adapter,
        run_dir=run_dir,
        include_pairs=False,
        resume=True,
        retry_errors=True,
    )
    assert calls == [0, 1, 0]
    assert [item["state"] for item in final.records] == [
        ScoreState.ABSTAIN.value,
        ScoreState.ABSTAIN.value,
    ]


def test_incidental_abstain_text_is_an_invalid_response(
    make_rendered_case,
) -> None:
    task = _task(make_rendered_case(PatternId.TRANSFER, 42, 0))
    response = ProviderResponse(
        raw_response="The model says ABSTAIN is not warranted.",
        parsed_answer=None,
        status="ok",
        model="test-local-vlm",
    )
    assert score_response(task, response) is ScoreState.INVALID_RESPONSE


def test_local_adapter_supports_explicit_cpu_mode(tmp_path: Path) -> None:
    model_path = tmp_path / "weights.gguf"
    projector_path = tmp_path / "projector.gguf"
    model_path.write_bytes(b"model")
    projector_path.write_bytes(b"projector")
    adapter = LocalLlamaServerAdapter(
        executable=sys.executable,
        model_path=model_path,
        mmproj_path=projector_path,
        log_path=tmp_path / "server.log",
        device="CPU",
        gpu_layers=0,
        model_name="test/model",
        model_revision="test-revision",
        model_license="test-license",
        weight_quantization="test-q4",
        projector_quantization="test-q8",
    )
    assert adapter.metadata["cpu_only"] is True
    assert adapter.metadata["mtmd_batch_max_tokens"] == 1024
    adapter._account_request()
    adapter._account_request()
    assert adapter._requests_on_server == 2
    adapter._account_request()
    assert adapter._requests_on_server == 0
    with pytest.raises(ProviderError, match="CPU with zero GPU layers"):
        LocalLlamaServerAdapter(
            executable=sys.executable,
            model_path=model_path,
            mmproj_path=projector_path,
            log_path=tmp_path / "invalid.log",
            device="CPU",
            gpu_layers=1,
            model_name="test/model",
            model_revision="test-revision",
            model_license="test-license",
            weight_quantization="test-q4",
            projector_quantization="test-q8",
        )


def _adapter_for_runtime_settings(tmp_path: Path, **settings: object) -> LocalLlamaServerAdapter:
    tmp_path.mkdir(parents=True, exist_ok=True)
    model_path = tmp_path / "settings-model.gguf"
    projector_path = tmp_path / "settings-projector.gguf"
    model_path.write_bytes(b"model")
    projector_path.write_bytes(b"projector")
    return LocalLlamaServerAdapter(
        executable=sys.executable,
        model_path=model_path,
        mmproj_path=projector_path,
        log_path=tmp_path / "settings-server.log",
        model_name="test/model",
        model_revision="test-revision",
        model_license="test-license",
        weight_quantization="test-q4",
        projector_quantization="test-q8",
        **settings,
    )


def test_llama_runtime_batch_and_vulkan_settings_are_frozen_and_child_scoped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (
        "DISABLE_VULKAN_OBS_CAPTURE",
        "VK_LOADER_LAYERS_DISABLE",
        "VK_LOADER_DEBUG",
    ):
        monkeypatch.setenv(name, "parent-value")

    defaults = _adapter_for_runtime_settings(tmp_path / "default")
    default_command = defaults._server_command()
    assert default_command[default_command.index("--batch-size") + 1] == "2048"
    assert default_command[default_command.index("--ubatch-size") + 1] == "512"
    assert default_command[default_command.index("--flash-attn") + 1] == "auto"
    assert all(
        name not in defaults._server_environment()
        for name in (
            "DISABLE_VULKAN_OBS_CAPTURE",
            "VK_LOADER_LAYERS_DISABLE",
            "VK_LOADER_DEBUG",
        )
    )

    tuned = _adapter_for_runtime_settings(
        tmp_path / "tuned",
        batch_size=512,
        ubatch_size=128,
        mtmd_batch_max_tokens=256,
        disable_obs_vulkan_capture=True,
        disable_vulkan_implicit_layers=True,
        vulkan_loader_debug="error,warn,layer",
    )
    command = tuned._server_command()
    assert command[command.index("--batch-size") + 1] == "512"
    assert command[command.index("--ubatch-size") + 1] == "128"
    assert command[command.index("--mtmd-batch-max-tokens") + 1] == "256"
    environment = tuned._server_environment()
    assert environment["DISABLE_VULKAN_OBS_CAPTURE"] == "1"
    assert environment["VK_LOADER_LAYERS_DISABLE"] == "~implicit~"
    assert environment["VK_LOADER_DEBUG"] == "error,warn,layer"
    assert tuned.metadata["batch_size"] == 512
    assert tuned.metadata["ubatch_size"] == 128
    assert tuned.metadata["flash_attention_requested"] == "auto"
    assert tuned.metadata["vulkan_layer_diagnostics"] == {
        "disable_obs_capture": True,
        "disable_all_implicit_layers": True,
        "loader_debug": "error,warn,layer",
    }
    assert tuned.metadata != defaults.metadata


def test_llama_runtime_rejects_invalid_batch_and_loader_debug_settings(
    tmp_path: Path,
) -> None:
    with pytest.raises(ProviderError, match="Invalid local inference settings"):
        _adapter_for_runtime_settings(tmp_path / "batch", batch_size=64, ubatch_size=128)
    with pytest.raises(ProviderError, match="loader debug level is unsupported"):
        _adapter_for_runtime_settings(tmp_path / "debug", vulkan_loader_debug="secret")


def test_gpu_backend_evidence_requires_layer_offload_and_multimodal_backend() -> None:
    complete_log = """Vulkan0: Intel Iris Xe
load_tensors: offloaded 29/29 layers to GPU
mtmd_backends: using Vulkan0 backend
"""
    layers, vision_backend, excerpt = _gpu_backend_evidence(complete_log, "Vulkan0")
    assert layers == 29
    assert vision_backend is True
    assert any("offloaded 29/29" in line for line in excerpt)

    with pytest.raises(ProviderError, match="model-layer offload"):
        _gpu_backend_evidence("Vulkan0: Intel Iris Xe", "Vulkan0")
    with pytest.raises(ProviderError, match="multimodal backend"):
        _gpu_backend_evidence("Vulkan0: Intel Iris Xe\noffloaded 29/29 layers to GPU", "Vulkan0")

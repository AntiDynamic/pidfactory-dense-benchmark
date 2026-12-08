from __future__ import annotations

import base64
import json
import os

import pytest

from pidfactory.cli import _load_project_env
from pidfactory.cloud_vlm import GeminiGenerateContentAdapter, OpenAIResponsesAdapter
from pidfactory.errors import ProviderError
from pidfactory.evaluate import preflight_evaluation
from pidfactory.model_io import InputCondition, ModelFacingRequest, answer_response_schema


def _request() -> ModelFacingRequest:
    return ModelFacingRequest(
        image_bytes=b"validated-png-bytes",
        question="How many vessels are visible?",
        response_schema=answer_response_schema("integer"),
        generation_settings={"temperature": 0.0, "max_tokens": 96},
        input_condition=InputCondition.IMAGE_QUESTION,
        prompt_version="v1",
    )


def _adapter(
    cls: type[OpenAIResponsesAdapter] | type[GeminiGenerateContentAdapter], transport: object
) -> OpenAIResponsesAdapter | GeminiGenerateContentAdapter:
    return cls(
        model="",
        api_key="test-secret-value",
        allow_network=True,
        allow_spend=True,
        max_usd=0.25,
        transport=transport,  # type: ignore[arg-type]
    )


def test_openai_sends_only_prompt_schema_and_validated_image() -> None:
    captured: dict[str, object] = {}

    def transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> tuple[int, bytes]:
        captured.update(url=url, headers=headers, body=json.loads(body), timeout=timeout)
        return 200, json.dumps(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": '{"answer":2,"confidence":null}'}
                        ],
                    }
                ],
                "usage": {"input_tokens": 1200, "output_tokens": 8},
            }
        ).encode()

    adapter = _adapter(OpenAIResponsesAdapter, transport)
    response = adapter.answer(_request(), index=0)
    payload = captured["body"]
    assert isinstance(payload, dict)
    serialized = json.dumps(payload)
    assert "reference_answer" not in serialized
    assert "answer_key" not in serialized
    assert "task_id" not in serialized
    content = payload["input"][0]["content"]
    image_url = content[1]["image_url"]
    assert image_url.startswith("data:image/png;base64,")
    assert base64.b64decode(image_url.split(",", maxsplit=1)[1]) == b"validated-png-bytes"
    assert captured["headers"]["Authorization"] == "Bearer test-secret-value"
    assert "test-secret-value" not in serialized
    assert response.parsed_answer == 2
    assert response.token_usage == {"input": 1200, "output": 8}
    assert response.estimated_cost_usd == pytest.approx(0.0001848)
    assert payload["model"] == "gpt-4o-mini"
    assert "reasoning" not in payload
    assert "temperature" not in payload
    openai_schema = payload["text"]["format"]["schema"]
    assert openai_schema["properties"]["answer"]["anyOf"][1] == {
        "type": "string",
        "enum": ["ABSTAIN"],
    }
    assert '"const"' not in json.dumps(openai_schema)
    assert adapter.generation_settings == {}
    assert "max_output_tokens" not in payload
    assert response.performance["image_preprocessing"].startswith("original validated PNG")
    assert "test-secret-value" not in json.dumps(adapter.metadata)


def test_gemini_inline_image_and_response_usage() -> None:
    captured: dict[str, object] = {}

    def transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> tuple[int, bytes]:
        captured.update(url=url, headers=headers, body=json.loads(body))
        return 200, json.dumps(
            {
                "candidates": [
                    {"content": {"parts": [{"text": '{"answer": "ABSTAIN", "confidence": null}'}]}}
                ],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 6},
            }
        ).encode()

    adapter = _adapter(GeminiGenerateContentAdapter, transport)
    response = adapter.answer(_request(), index=0)
    payload = captured["body"]
    assert isinstance(payload, dict)
    parts = payload["contents"][0]["parts"]
    assert base64.b64decode(parts[0]["inlineData"]["data"]) == b"validated-png-bytes"
    assert parts[0]["inlineData"]["mimeType"] == "image/png"
    assert "inline_data" not in json.dumps(payload)
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    assert payload["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 128}
    assert "maxOutputTokens" not in payload["generationConfig"]
    assert "temperature" not in payload["generationConfig"]
    assert captured["url"].endswith("/gemini-2.5-flash:generateContent")
    assert captured["headers"]["x-goog-api-key"] == "test-secret-value"
    assert response.status == "abstain"
    assert response.parsed_answer is None
    assert response.token_usage == {"input": 900, "output": 6}
    assert response.estimated_cost_usd == pytest.approx(0.000285)
    assert adapter.model == "gemini-2.5-flash"
    assert adapter.generation_settings == {"thinking_budget": 128}
    assert adapter.metadata["billable"] is True
    assert "eligible Google projects" in adapter.metadata["billing_tier_note"]
    preflight = preflight_evaluation([], adapter=adapter, max_usd=2.0)
    assert preflight["network_allowed"] is True
    assert preflight["spend_allowed"] is True
    assert preflight["worst_case_usd"] == 0.0


def test_gemini_31_flash_lite_uses_model_specific_endpoint_and_thinking_config() -> None:
    captured: dict[str, object] = {}

    def transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> tuple[int, bytes]:
        captured.update(url=url, body=json.loads(body))
        return 200, json.dumps(
            {
                "candidates": [
                    {"content": {"parts": [{"text": '{"answer": 2, "confidence": null}'}]}}
                ],
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 4},
            }
        ).encode()

    adapter = GeminiGenerateContentAdapter(
        model="gemini-3.1-flash-lite",
        api_key="test-secret-value",
        allow_network=True,
        allow_spend=True,
        max_usd=None,
        transport=transport,
    )
    response = adapter.answer(_request(), index=0)

    assert captured["url"].endswith("/gemini-3.1-flash-lite:generateContent")
    assert captured["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "MINIMAL"}
    assert "responseJsonSchema" in captured["body"]["generationConfig"]
    assert response.estimated_cost_usd == pytest.approx(0.000031)


def test_cloud_adapters_reject_unallowlisted_models() -> None:
    with pytest.raises(ProviderError, match="not supported"):
        OpenAIResponsesAdapter(
            model="gpt-nonexistent",
            api_key="test-secret-value",
            allow_network=True,
            allow_spend=True,
            max_usd=None,
        )


def test_gpt55_uses_original_diagram_and_reasoning_token_headroom() -> None:
    captured: dict[str, object] = {}

    def transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> tuple[int, bytes]:
        captured["body"] = json.loads(body)
        return 200, json.dumps(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": '{"answer":2,"confidence":null}'}
                        ],
                    }
                ],
                "usage": {"input_tokens": 10, "output_tokens": 4},
            }
        ).encode()

    adapter = OpenAIResponsesAdapter(
        model="gpt-5.5",
        api_key="test-secret-value",
        allow_network=True,
        allow_spend=True,
        max_usd=None,
        max_tokens=25_000,
        transport=transport,
    )
    adapter.answer(_request(), index=0)

    body = captured["body"]
    assert body["input"][0]["content"][1]["detail"] == "original"
    assert body["max_output_tokens"] == 25_000


def test_gemini_31_pro_uses_supported_low_thinking_level() -> None:
    captured: dict[str, object] = {}

    def transport(
        url: str, headers: dict[str, str], body: bytes, timeout: float
    ) -> tuple[int, bytes]:
        captured["body"] = json.loads(body)
        return 200, json.dumps(
            {
                "candidates": [
                    {"content": {"parts": [{"text": '{"answer":2,"confidence":null}'}]}}
                ],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4},
            }
        ).encode()

    adapter = GeminiGenerateContentAdapter(
        model="gemini-3.1-pro-preview",
        api_key="test-secret-value",
        allow_network=True,
        allow_spend=True,
        max_usd=None,
        transport=transport,
    )
    adapter.answer(_request(), index=0)
    assert captured["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "LOW"}


def test_cloud_response_parser_rejects_extra_text_and_loose_objects() -> None:
    for raw in (
        'prefix {"answer": true, "confidence": null}',
        '{"answer": true, "confidence": null, "task_id": "leak"}',
    ):

        def transport(
            url: str,
            headers: dict[str, str],
            body: bytes,
            timeout: float,
            raw_value: str = raw,
        ) -> tuple[int, bytes]:
            del url, headers, body, timeout
            return 200, json.dumps(
                {
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "output_text", "text": raw_value}],
                        }
                    ],
                    "usage": {},
                }
            ).encode()

        adapter = _adapter(
            OpenAIResponsesAdapter,
            transport,
        )
        assert adapter.answer(_request(), index=0).parsed_answer is None


def test_cloud_adapter_refuses_question_only_and_sanitizes_http_error() -> None:
    adapter = _adapter(OpenAIResponsesAdapter, lambda *_: (401, b"secret echoed"))
    request = _request()
    question_only = ModelFacingRequest(
        image_bytes=None,
        question=request.question,
        response_schema=request.response_schema,
        generation_settings=request.generation_settings,
        input_condition=InputCondition.QUESTION_ONLY,
    )
    with pytest.raises(ProviderError, match="image-question"):
        adapter.answer(question_only, index=0)

    with pytest.raises(ProviderError) as error:
        adapter.answer(request, index=0)
    assert error.value.details == {"http_status": 401}
    assert "secret echoed" not in str(error.value)


def test_dotenv_loader_does_not_override_process_environment(tmp_path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "# example\nOPENAI_API_KEY='file-secret'\nexport GEMINI_API_KEY=file-google-secret\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    _load_project_env(env_path)
    assert os.environ["OPENAI_API_KEY"] == "file-secret"
    assert os.environ["GEMINI_API_KEY"] == "file-google-secret"
    monkeypatch.setenv("OPENAI_API_KEY", "environment-secret")
    _load_project_env(env_path)
    assert os.environ["OPENAI_API_KEY"] == "environment-secret"

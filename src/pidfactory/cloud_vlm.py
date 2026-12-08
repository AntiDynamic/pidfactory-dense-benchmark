"""Small, guarded official cloud VLM adapters using the standard library."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from pidfactory.errors import ProviderError
from pidfactory.evaluate import LiveProviderAdapter, build_prompt
from pidfactory.model_io import ModelFacingRequest, ProviderResponse

JsonTransport = Callable[[str, dict[str, str], bytes, float], tuple[int, bytes]]


def _urlopen_transport(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        # Do not persist provider error bodies; they are not needed for diagnosis and can
        # contain user data or request echoes. The stable HTTP code is sufficient.
        raise ProviderError(
            "provider_http_error",
            "The cloud provider rejected the inference request.",
            {"http_status": exc.code},
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(
            "provider_transport_error",
            "The cloud inference request failed or timed out.",
            {"error_type": type(exc).__name__},
        ) from None


def _parse_answer(raw: str) -> tuple[object | None, str]:
    """Strictly accept one JSON object with exactly answer and confidence fields."""
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return None, "ok"
    if not isinstance(value, dict) or set(value) != {"answer", "confidence"}:
        return None, "ok"
    answer = value["answer"]
    if isinstance(answer, str) and answer.strip().upper() == "ABSTAIN":
        return None, "abstain"
    if answer is None or isinstance(answer, list | dict | float):
        return None, "ok"
    return answer, "ok"


def _openai_compatible_schema(value: Any) -> Any:
    """Translate JSON Schema const keywords to the supported single-value enum form."""
    if isinstance(value, dict):
        result = {key: _openai_compatible_schema(item) for key, item in value.items()}
        if "const" in result:
            constant = result.pop("const")
            result.setdefault(
                "type",
                "null"
                if constant is None
                else "boolean"
                if isinstance(constant, bool)
                else "integer"
                if isinstance(constant, int)
                else "number"
                if isinstance(constant, float)
                else "string",
            )
            result["enum"] = [constant]
        return result
    if isinstance(value, list):
        return [_openai_compatible_schema(item) for item in value]
    return value


class _CloudVLMAdapter(LiveProviderAdapter):
    """Shared budget gate, request construction and response normalization."""

    endpoint = ""
    structured_output_mode = ""
    provider_name: str
    default_model: str
    supported_models: dict[str, tuple[float, float]] = {}
    api_name: str
    billable = True
    input_price_per_million = 0.0
    output_price_per_million = 0.0

    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        allow_network: bool,
        allow_spend: bool,
        max_usd: float | None,
        request_timeout: float = 120.0,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        input_price_per_million: float | None = None,
        output_price_per_million: float | None = None,
        transport: JsonTransport = _urlopen_transport,
    ) -> None:
        if not api_key.strip():
            raise ProviderError("provider_credentials_missing", "Cloud API key is not configured.")
        if request_timeout <= 0 or (max_tokens is not None and max_tokens < 1) or temperature < 0:
            raise ProviderError("provider_settings_invalid", "Invalid cloud request settings.")
        super().__init__(
            provider=self.provider_name,
            model=model or self.default_model,
            allow_network=allow_network,
            allow_spend=allow_spend,
            max_usd=max_usd,
            billable=self.billable,
        )
        if self.model not in self.supported_models:
            raise ProviderError(
                "provider_model_unsupported",
                "The selected model is not supported by this adapter.",
                {"provider": self.provider_name, "supported_models": sorted(self.supported_models)},
            )
        self.input_price_per_million, self.output_price_per_million = self.supported_models[
            self.model
        ]
        if (input_price_per_million, output_price_per_million) not in {
            (None, None),
            self.supported_models[self.model],
        }:
            raise ProviderError("provider_settings_invalid", "Model pricing cannot be overridden.")
        self._api_key = api_key
        self.request_timeout = request_timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.generation_settings: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            self.generation_settings["max_output_tokens"] = max_tokens
        self.prompt_version = "v1"
        self._transport = transport

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self.model,
            "label": self.label,
            "api": self.api_name,
            "structured_output_mode": self.structured_output_mode,
            "prompt_version": self.prompt_version,
            "generation_settings": dict(self.generation_settings),
            "billable": self.billable,
            "pricing_usd_per_million_tokens": {
                "input": self.input_price_per_million,
                "output": self.output_price_per_million,
            },
            "billing_tier_note": getattr(self, "billing_tier_note", None),
            "credential_value_recorded": False,
        }

    def _request_body(self, request: ModelFacingRequest) -> dict[str, Any]:
        raise NotImplementedError

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _extract_text_and_usage(self, payload: dict[str, Any]) -> tuple[str, dict[str, int]]:
        raise NotImplementedError

    def answer(self, request: ModelFacingRequest, *, index: int) -> ProviderResponse:
        del index
        if request.input_condition.value != "image_question" or request.image_bytes is None:
            raise ProviderError(
                "cloud_image_input_required",
                "Cloud inference only accepts validated image-question requests.",
            )
        body = json.dumps(self._request_body(request), separators=(",", ":")).encode("utf-8")
        started = time.perf_counter()
        status_code, response_bytes = self._transport(
            self.endpoint, self._headers(), body, self.request_timeout
        )
        latency_ms = round((time.perf_counter() - started) * 1000)
        if not 200 <= status_code < 300:
            raise ProviderError(
                "provider_http_error",
                "The cloud provider returned a non-success status.",
                {"http_status": status_code},
            )
        try:
            payload = json.loads(response_bytes)
            raw, usage = self._extract_text_and_usage(payload)
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                "provider_response_invalid",
                "The provider response did not match the expected API structure.",
                {"error_type": type(exc).__name__},
            ) from None
        parsed, answer_status = _parse_answer(raw)
        cost = (
            usage.get("input", 0) * self.input_price_per_million
            + usage.get("output", 0) * self.output_price_per_million
        ) / 1_000_000
        return ProviderResponse(
            raw_response=raw,
            parsed_answer=parsed,
            status=answer_status,
            model=self.model,
            latency_ms=latency_ms,
            token_usage=usage,
            estimated_cost_usd=cost,
            performance={
                "http_status": status_code,
                "image_mime_type": "image/png",
                "image_bytes": len(request.image_bytes),
                "image_preprocessing": "original validated PNG bytes; no client resize",
                "prompt_version": self.prompt_version,
                "provider_model_returned": payload.get("model") or payload.get("modelVersion"),
                "provider_usage_metadata_available": bool(
                    usage.get("input") or usage.get("output")
                ),
            },
        )

    def _prompt(self, request: ModelFacingRequest) -> str:
        return build_prompt(request.question, prompt_version="v1")


class OpenAIResponsesAdapter(_CloudVLMAdapter):
    """OpenAI GPT-4o mini Responses API adapter."""

    provider_name = "openai"
    label = "OPENAI_PAID_API"
    default_model = "gpt-4o-mini"
    api_name = "responses"
    structured_output_mode = "strict_json_schema"
    endpoint = "https://api.openai.com/v1/responses"
    input_price_per_million = 0.15
    output_price_per_million = 0.60
    supported_models = {"gpt-4o-mini": (0.15, 0.60), "gpt-5.5": (5.0, 30.0)}

    def __init__(self, *, reasoning_effort: str = "low", **kwargs: Any) -> None:
        if reasoning_effort not in {"none", "low", "medium", "high", "xhigh"}:
            raise ProviderError(
                "provider_settings_invalid",
                "Reasoning effort must be none, low, medium, high, or xhigh.",
            )
        self.reasoning_effort = reasoning_effort
        super().__init__(**kwargs)
        self.generation_settings = {}
        if self.max_tokens is not None:
            self.generation_settings["max_output_tokens"] = self.max_tokens

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def _request_body(self, request: ModelFacingRequest) -> dict[str, Any]:
        image = base64.b64encode(request.image_bytes or b"").decode("ascii")
        body = {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": self._prompt(request)},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/png;base64,{image}",
                            "detail": "original" if self.model == "gpt-5.5" else "high",
                        },
                    ],
                }
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "pidfactory_answer",
                    "strict": True,
                    "schema": _openai_compatible_schema(request.response_schema),
                }
            },
            "store": False,
        }
        if self.max_tokens is not None:
            body["max_output_tokens"] = self.max_tokens
        return body

    def _extract_text_and_usage(self, payload: dict[str, Any]) -> tuple[str, dict[str, int]]:
        output: list[str] = []
        for item in payload["output"]:
            if item.get("type") == "message":
                output.extend(
                    str(content["text"])
                    for content in item.get("content", [])
                    if content.get("type") == "output_text" and "text" in content
                )
        usage_value = payload.get("usage", {})
        return "".join(output), {
            "input": int(usage_value.get("input_tokens", 0)),
            "output": int(usage_value.get("output_tokens", 0)),
        }


class GeminiGenerateContentAdapter(_CloudVLMAdapter):
    """Google Gemini 2.5 Flash adapter with explicit network and spend opt-ins."""

    provider_name = "gemini"
    label = "GEMINI_PAID_API"
    default_model = "gemini-2.5-flash"
    api_name = "generateContent"
    structured_output_mode = "json_mime_type_with_local_strict_parser"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    billable = True
    input_price_per_million = 0.30
    output_price_per_million = 2.50
    billing_tier_note = (
        "Gemini 2.5 Flash is free on eligible Google projects and paid on billed projects."
    )
    supported_models = {
        "gemini-2.5-flash": (0.30, 2.50),
        "gemini-3-flash-preview": (0.50, 3.0),
        "gemini-3.1-flash-lite": (0.25, 1.50),
        "gemini-3.1-pro-preview": (2.0, 12.0),
    }

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.endpoint = self.endpoint.format(model=self.model)
        self.generation_settings = {"thinking_budget": 128}
        if self.max_tokens is not None:
            self.generation_settings["max_output_tokens"] = self.max_tokens

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

    def _request_body(self, request: ModelFacingRequest) -> dict[str, Any]:
        parts: list[dict[str, Any]] = [
            {
                "inline_data": {
                    "mime_type": "image/png",
                    "data": base64.b64encode(request.image_bytes or b"").decode("ascii"),
                }
            },
            {"text": self._prompt(request)},
        ]
        generation_config: dict[str, Any] = {
            "responseMimeType": "application/json",
            "responseJsonSchema": request.response_schema,
        }
        if self.model.startswith("gemini-3"):
            thinking_level = "LOW" if self.model == "gemini-3.1-pro-preview" else "MINIMAL"
            generation_config["thinkingConfig"] = {"thinkingLevel": thinking_level}
        else:
            generation_config["thinkingConfig"] = {"thinkingBudget": 128}
        if self.max_tokens is not None:
            generation_config["maxOutputTokens"] = self.max_tokens
        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": generation_config,
        }

    def _extract_text_and_usage(self, payload: dict[str, Any]) -> tuple[str, dict[str, int]]:
        candidate = payload["candidates"][0]
        raw = "".join(str(part.get("text", "")) for part in candidate["content"]["parts"])
        usage_value = payload.get("usageMetadata", {})
        return raw, {
            "input": int(usage_value.get("promptTokenCount", 0)),
            "output": int(usage_value.get("candidatesTokenCount", 0)),
        }

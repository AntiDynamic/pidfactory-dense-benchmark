"""Loopback-only, offline llama.cpp server adapter for local vision models."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pidfactory.errors import ProviderError
from pidfactory.model_io import InputCondition, ModelFacingRequest, ProviderResponse

_SYSTEM_PROMPT = (
    "You are answering a question about the provided synthetic engineering diagram. "
    "Use only the image and question. If the required information is not visible or legible, "
    'respond with ABSTAIN. Return a JSON object with "answer" and "confidence": null.'
)
LOCAL_PROMPT_VERSION = "m19_local_v1"
MATCHED_PROMPT_VERSION = "m19_matched_v1"


def build_local_prompt(
    question: str,
    *,
    input_condition: InputCondition = InputCondition.IMAGE_QUESTION,
    prompt_version: str = LOCAL_PROMPT_VERSION,
    graph_evidence: str | None = None,
) -> str:
    if prompt_version == LOCAL_PROMPT_VERSION:
        if input_condition != InputCondition.IMAGE_QUESTION:
            raise ProviderError(
                "prompt_condition_invalid", "Legacy prompt supports image input only."
            )
        instruction = _SYSTEM_PROMPT
    elif prompt_version == MATCHED_PROMPT_VERSION:
        instruction = (
            "You are answering a question about a synthetic engineering diagram. "
            "Use only evidence included in this request. If that evidence is insufficient, "
            'respond with ABSTAIN. Return one JSON object with "answer" and "confidence": null.'
        )
    else:
        raise ProviderError("prompt_version_unsupported", "Requested local prompt is unsupported.")
    evidence = f"\nDiagram facts: {graph_evidence}" if graph_evidence is not None else ""
    return f"{instruction}{evidence}\nQuestion: {question}"


def parse_local_response(raw_content: str) -> tuple[object | None, str]:
    """Parse exactly the returned JSON answer; incidental ABSTAIN text is not abstention."""
    safe_content = re.sub(r"(?s)<think>.*?</think>", "", raw_content).strip()
    decoder = json.JSONDecoder()
    start = safe_content.find("{")
    if start < 0:
        return None, "ok"
    try:
        value, _ = decoder.raw_decode(safe_content[start:])
    except json.JSONDecodeError:
        return None, "ok"
    if not isinstance(value, dict) or "answer" not in value:
        return None, "ok"
    answer = value["answer"]
    if isinstance(answer, str) and answer.strip().upper() == "ABSTAIN":
        return None, "abstain"
    return answer, "ok"


def build_chat_payload(request: ModelFacingRequest, *, model: str) -> dict[str, Any]:
    """Build a wire payload exclusively from the four safe request fields."""
    prompt = build_local_prompt(
        request.question,
        input_condition=request.input_condition,
        prompt_version=request.prompt_version,
        graph_evidence=request.graph_evidence,
    )
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    if request.image_bytes is not None:
        image = base64.b64encode(request.image_bytes).decode("ascii")
        content.append(
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}}
        )
    settings = request.generation_settings
    return {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": content,
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "pidfactory_answer", "schema": request.response_schema},
        },
        "temperature": settings.get("temperature", 0.0),
        "seed": settings.get("seed", 42),
        "max_tokens": settings.get("max_tokens", 96),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _gpu_backend_evidence(log: str, device: str) -> tuple[int, bool, list[str]]:
    """Extract explicit model-layer and multimodal-backend evidence from startup logs."""
    offloads = [
        int(count)
        for count in re.findall(r"offloaded\s+(\d+)\s*/\s*\d+\s+layers", log, re.IGNORECASE)
    ]
    confirmed_layers = max(offloads, default=0)
    device_match = device.casefold() in log.casefold()
    multimodal_match = (
        re.search(rf"mtmd_backends:\s+using\s+{re.escape(device)}\s+backend", log, re.IGNORECASE)
        is not None
    )
    if confirmed_layers <= 0 or not device_match:
        raise ProviderError(
            "gpu_offload_unconfirmed",
            "Startup log did not confirm GPU model-layer offload on the requested device.",
            {"device_requested": device},
        )
    if not multimodal_match:
        raise ProviderError(
            "gpu_multimodal_backend_unconfirmed",
            "Startup log did not confirm the multimodal backend on the requested GPU.",
            {"device_requested": device},
        )
    keywords = ("vulkan", "offload", "mmproj", "mtmd", "buffer size")
    excerpt = [
        line[:500] for line in log.splitlines() if any(word in line.casefold() for word in keywords)
    ][:80]
    return confirmed_layers, multimodal_match, excerpt


class LocalLlamaServerAdapter:
    """Start a local llama-server, bound to IPv4 loopback and forced offline."""

    label = "LOCAL"

    def __init__(
        self,
        *,
        executable: str | Path,
        model_path: str | Path,
        mmproj_path: str | Path,
        log_path: Path,
        device: str = "Vulkan0",
        gpu_layers: int = 99,
        context_size: int = 2048,
        batch_size: int = 2048,
        ubatch_size: int = 512,
        flash_attention: str = "auto",
        request_timeout: float = 300.0,
        startup_timeout: float = 300.0,
        model_name: str,
        model_revision: str,
        model_license: str,
        weight_quantization: str,
        projector_quantization: str,
        input_condition: InputCondition = InputCondition.IMAGE_QUESTION,
        prompt_version: str = LOCAL_PROMPT_VERSION,
        image_min_tokens: int = 1024,
        mtmd_batch_max_tokens: int = 1024,
        max_requests_per_server: int = 3,
        disable_obs_vulkan_capture: bool = False,
        disable_vulkan_implicit_layers: bool = False,
        vulkan_loader_debug: str | None = None,
        temperature: float = 0.0,
        seed: int = 42,
        max_tokens: int = 96,
    ) -> None:
        resolved_exe = shutil.which(str(executable))
        if resolved_exe is None:
            candidate = Path(executable)
            if candidate.is_file():
                resolved_exe = str(candidate.resolve())
        if resolved_exe is None:
            raise ProviderError("llama_server_missing", "llama-server executable was not found.")
        self.executable = Path(resolved_exe).resolve()
        self.model_path = Path(model_path).resolve(strict=True)
        self.mmproj_path = Path(mmproj_path).resolve(strict=True)
        if (
            gpu_layers < 0
            or context_size < 512
            or batch_size < 1
            or ubatch_size < 1
            or ubatch_size > batch_size
            or flash_attention not in {"auto", "on", "off"}
            or request_timeout <= 0
            or startup_timeout <= 0
        ):
            raise ProviderError("local_settings_invalid", "Invalid local inference settings.")
        cpu_only = device.casefold() == "cpu"
        if (cpu_only and gpu_layers != 0) or (
            not cpu_only and (gpu_layers < 1 or not device.casefold().startswith("vulkan"))
        ):
            raise ProviderError(
                "device_settings_invalid",
                "Choose CPU with zero GPU layers, or a Vulkan device with at least one GPU layer.",
            )
        if cpu_only and (
            disable_obs_vulkan_capture
            or disable_vulkan_implicit_layers
            or vulkan_loader_debug is not None
        ):
            raise ProviderError(
                "local_settings_invalid", "Vulkan layer settings require a Vulkan device."
            )
        loader_debug_levels = {"error", "warn", "info", "debug", "layer", "driver"}
        normalized_loader_debug = None
        if vulkan_loader_debug is not None:
            levels = [level.strip().casefold() for level in vulkan_loader_debug.split(",")]
            if not levels or any(not level or level not in loader_debug_levels for level in levels):
                raise ProviderError(
                    "local_settings_invalid", "Vulkan loader debug level is unsupported."
                )
            normalized_loader_debug = ",".join(dict.fromkeys(levels))
        if not model_name.strip() or not model_revision.strip():
            raise ProviderError(
                "model_provenance_required",
                "Local evaluation requires an explicit model ID and revision.",
            )
        if not weight_quantization.strip() or not projector_quantization.strip():
            raise ProviderError(
                "quantization_provenance_required",
                "Local evaluation requires explicit weight and projector quantization labels.",
            )
        if (
            max_tokens < 1
            or image_min_tokens < 1
            or mtmd_batch_max_tokens < 1
            or max_requests_per_server < 1
        ):
            raise ProviderError(
                "local_settings_invalid",
                "Token settings and max_requests_per_server must be positive.",
            )
        self.cpu_only = cpu_only
        self.device = device
        self.gpu_layers = gpu_layers
        self.context_size = context_size
        self.batch_size = batch_size
        self.ubatch_size = ubatch_size
        self.flash_attention = flash_attention
        self.request_timeout = request_timeout
        self.startup_timeout = startup_timeout
        self.model = model_name
        self.model_revision = model_revision
        if not model_license.strip():
            raise ProviderError(
                "model_license_required", "Local evaluation requires an explicit model license."
            )
        self.model_license = model_license
        self.weight_quantization = weight_quantization
        self.projector_quantization = projector_quantization
        if (
            prompt_version == LOCAL_PROMPT_VERSION
            and input_condition != InputCondition.IMAGE_QUESTION
        ):
            raise ProviderError(
                "prompt_condition_invalid", "Legacy prompt supports image input only."
            )
        if prompt_version not in {LOCAL_PROMPT_VERSION, MATCHED_PROMPT_VERSION}:
            raise ProviderError(
                "prompt_version_unsupported", "Requested local prompt is unsupported."
            )
        self.input_condition = input_condition
        self.prompt_version = prompt_version
        self.image_min_tokens = image_min_tokens
        self.mtmd_batch_max_tokens = mtmd_batch_max_tokens
        self.max_requests_per_server = max_requests_per_server
        self.disable_obs_vulkan_capture = disable_obs_vulkan_capture
        self.disable_vulkan_implicit_layers = disable_vulkan_implicit_layers
        self.vulkan_loader_debug = normalized_loader_debug
        self.generation_settings = {
            "temperature": temperature,
            "seed": seed,
            "max_tokens": max_tokens,
        }
        self.log_path = log_path.resolve()
        self.port = self._unused_loopback_port()
        self.process: subprocess.Popen[bytes] | None = None
        self._log_handle: Any | None = None
        self._base_url = f"http://127.0.0.1:{self.port}"
        self._confirmed_gpu_layers = 0
        self._vision_backend_confirmed = False
        self._backend_excerpt: list[str] = []
        self._server_start_count = 0
        self._requests_on_server = 0
        self.weight_sha256 = _sha256(self.model_path)
        self.projector_sha256 = _sha256(self.mmproj_path)
        version = subprocess.run(
            [str(self.executable), "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.build_version = (version.stdout or version.stderr).strip()

    @staticmethod
    def _unused_loopback_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "provider": "local_llama_cpp",
            "label": self.label,
            "model": self.model,
            "model_revision": self.model_revision,
            "model_license": self.model_license,
            "model_quantization": self.weight_quantization,
            "projector_quantization": self.projector_quantization,
            "model_sha256": self.weight_sha256,
            "projector_sha256": self.projector_sha256,
            "llama_cpp_build": self.build_version,
            "backend_requested": self.device,
            "gpu_layers_requested": self.gpu_layers,
            "cpu_only": self.cpu_only,
            "context_size": self.context_size,
            "batch_size": self.batch_size,
            "ubatch_size": self.ubatch_size,
            "flash_attention_requested": self.flash_attention,
            "image_min_tokens": self.image_min_tokens,
            "mtmd_batch_max_tokens": self.mtmd_batch_max_tokens,
            "max_requests_per_server": self.max_requests_per_server,
            "vulkan_layer_diagnostics": {
                "disable_obs_capture": self.disable_obs_vulkan_capture,
                "disable_all_implicit_layers": self.disable_vulkan_implicit_layers,
                "loader_debug": self.vulkan_loader_debug,
            },
            "server_start_count": self._server_start_count,
            **self.generation_settings,
            "reasoning": "disabled; no chain-of-thought retained",
            "network_policy": "offline; server binds to 127.0.0.1 only",
            "model_weights_file": self.model_path.name,
            "projector_file": self.mmproj_path.name,
            "server_log_file": self.log_path.name,
            "prompt_version": self.prompt_version,
            "input_condition": self.input_condition.value,
            "gpu_offload_log_confirmed": self._confirmed_gpu_layers > 0,
            "model_layers_offloaded": self._confirmed_gpu_layers,
            "multimodal_gpu_backend_log_confirmed": self._vision_backend_confirmed,
            "backend_log_excerpt": list(self._backend_excerpt),
        }

    def _server_command(self) -> list[str]:
        """Return the exact llama-server arguments represented in frozen metadata."""
        return [
            str(self.executable),
            "-m",
            str(self.model_path),
            "--mmproj",
            str(self.mmproj_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--offline",
            "--device",
            self.device,
            "--mmproj-device",
            self.device,
            "-ngl",
            str(self.gpu_layers),
            "-c",
            str(self.context_size),
            "--batch-size",
            str(self.batch_size),
            "--ubatch-size",
            str(self.ubatch_size),
            "--flash-attn",
            self.flash_attention,
            "-np",
            "1",
            "--image-min-tokens",
            str(self.image_min_tokens),
            "--mtmd-batch-max-tokens",
            str(self.mtmd_batch_max_tokens),
            "--reasoning",
            "off",
            "--verbose",
            "--no-webui",
            "--metrics",
            "--alias",
            self.model,
        ]

    def _server_environment(self) -> dict[str, str]:
        """Set only requested Vulkan diagnostics in the server's child process."""
        environment = {
            **dict(os.environ),
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
        }
        diagnostic_variables = (
            "DISABLE_VULKAN_OBS_CAPTURE",
            "VK_LOADER_LAYERS_DISABLE",
            "VK_LOADER_DEBUG",
        )
        for variable in diagnostic_variables:
            environment.pop(variable, None)
        if self.disable_obs_vulkan_capture:
            environment["DISABLE_VULKAN_OBS_CAPTURE"] = "1"
        if self.disable_vulkan_implicit_layers:
            environment["VK_LOADER_LAYERS_DISABLE"] = "~implicit~"
        if self.vulkan_loader_debug:
            environment["VK_LOADER_DEBUG"] = self.vulkan_loader_debug
        return environment

    def start(self) -> None:
        """Launch once and wait for model readiness; fail if the child exits."""
        if self.process is not None and self.process.poll() is None:
            return
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = self.log_path.open("ab")
        command = self._server_command()
        environment = self._server_environment()
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=self._log_handle,
                stderr=subprocess.STDOUT,
                env=environment,
                creationflags=creation_flags,
            )
        except OSError as exc:
            self.close()
            raise ProviderError("llama_server_start_failed", str(exc)) from exc
        self._server_start_count += 1
        deadline = time.monotonic() + self.startup_timeout
        last_error = "server not ready"
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                return_code = self.process.returncode
                log = self._read_log_tail()
                self.close()
                raise ProviderError(
                    "llama_server_exited",
                    "Local llama-server exited before becoming ready.",
                    {"return_code": return_code, "log_tail": log},
                )
            try:
                with urllib.request.urlopen(f"{self._base_url}/health", timeout=2) as response:
                    if response.status == 200:
                        if not self.cpu_only:
                            self._require_gpu_log_evidence()
                        self._requests_on_server = 0
                        return
            except (OSError, urllib.error.URLError) as exc:
                last_error = str(exc)
            time.sleep(1)
        log = self._read_log_tail()
        self.close()
        raise ProviderError(
            "llama_server_start_timeout",
            "Local llama-server did not become ready before the startup timeout.",
            {"last_error": last_error, "log_tail": log},
        )

    def _read_log_tail(self) -> str:
        if not self.log_path.is_file():
            return ""
        lines = self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-80:])

    def _require_gpu_log_evidence(self) -> None:
        log = self.log_path.read_text(encoding="utf-8", errors="replace")
        try:
            (
                self._confirmed_gpu_layers,
                self._vision_backend_confirmed,
                self._backend_excerpt,
            ) = _gpu_backend_evidence(log, self.device)
        except ProviderError as exc:
            self.close()
            raise ProviderError(
                exc.code,
                exc.message,
                {**(exc.details or {}), "log_tail": log[-12000:]},
            ) from exc

    def answer(self, request: ModelFacingRequest, *, index: int) -> ProviderResponse:
        """Send only a safe image/question payload to this process's loopback API."""
        del index
        if self.process is None or self.process.poll() is not None:
            self.start()
        payload = build_chat_payload(request, model=self.model)
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        http_request = urllib.request.Request(
            f"{self._base_url}/v1/chat/completions",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(http_request, timeout=self.request_timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            self.close()
            return ProviderResponse(
                raw_response=json.dumps({"error": type(exc).__name__, "message": str(exc)}),
                parsed_answer=None,
                status="error",
                model=self.model,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        try:
            choices = result["choices"]
            content = choices[0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    str(item.get("text", "")) for item in content if isinstance(item, dict)
                )
            if not isinstance(content, str):
                raise TypeError("response content is not text")
        except (KeyError, IndexError, TypeError):
            self._account_request()
            return ProviderResponse(
                raw_response="invalid_local_response_schema",
                parsed_answer=None,
                status="error",
                model=self.model,
                latency_ms=elapsed_ms,
            )
        sanitized_content = re.sub(r"(?s)<think>.*?</think>", "", content).strip()
        parsed, status = parse_local_response(sanitized_content)
        usage = result.get("usage", {})
        token_usage = {
            key: int(usage[key])
            for key in ("prompt_tokens", "completion_tokens")
            if isinstance(usage, dict) and isinstance(usage.get(key), int)
        }
        timings = result.get("timings")
        performance = timings if isinstance(timings, dict) else {}
        if not performance:
            performance = {"wall_latency_ms": elapsed_ms}
        provider_response = ProviderResponse(
            raw_response=sanitized_content,
            parsed_answer=parsed,
            status=status,
            model=self.model,
            latency_ms=elapsed_ms,
            token_usage=token_usage,
            estimated_cost_usd=0.0,
            performance=performance,
        )
        self._account_request()
        return provider_response

    def _account_request(self) -> None:
        self._requests_on_server += 1
        if self._requests_on_server >= self.max_requests_per_server:
            self.close()

    def close(self) -> None:
        """Stop the local server and close its log file."""
        process = self.process
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        self.process = None
        self._requests_on_server = 0
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None

    def __enter__(self) -> LocalLlamaServerAdapter:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

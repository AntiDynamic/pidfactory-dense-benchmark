#!/usr/bin/env python3
"""Launch the local PIDFactory control panel."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

OPENAI_MODELS = {
    "gpt-5.4": (2.50, 15.00),
}
GEMINI_MODELS = {
    "gemini-2.5-flash": (0.30, 2.50),
}
MAX_LIVE_EVALUATION_USD = 0.25
MAX_PUBLIC_TASKS = 20

JUDGE_CONFIGS: dict[str, dict[str, Any]] = {
    "industrial_dense_v3": {
        "label": "Recommended · dense industrial P&ID challenge",
        "description": "High-resolution industrial sheets with multi-route filtering and a three-link measurement/controller/valve question.",
        "default_count": 1,
        "max_count": MAX_PUBLIC_TASKS,
        "base_max_attempts": 24,
    },
    "nested_composition": {
        "label": "Nested compositional challenge",
        "description": "Long route questions that combine required and avoided equipment constraints.",
        "default_count": 2,
        "max_count": MAX_PUBLIC_TASKS,
        "base_max_attempts": 80,
    },
    "capability_image_showcase": {
        "label": "Reasoning variety sampler",
        "description": "Crossing and junction decisions, route counting, and constrained reachability.",
        "default_count": 3,
        "max_count": MAX_PUBLIC_TASKS,
        "base_max_attempts": 240,
    },
}

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
STUDIO = ROOT / "studio"
PORT = int(os.environ.get("PORT", "8765"))
HOST = os.environ.get("STUDIO_HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pidfactory-studio")
_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()
_runs_lock = threading.Lock()
_request_times: dict[str, list[float]] = {}
_sample_status = "preparing"

sys.path.insert(0, str(ROOT / "src"))


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _run_path(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name) or name in {".", ".."}:
        raise ValueError("Run names may contain letters, numbers, dots, dashes, and underscores.")
    path = (RUNS / name).resolve()
    if path.parent != RUNS.resolve():
        raise ValueError("Run path must stay inside the local runs directory.")
    return path


def _run_summary(path: Path) -> dict[str, Any]:
    manifest_path = path / "manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
    evaluations: list[dict[str, Any]] = []
    eval_root = path / "evaluations"
    if eval_root.is_dir():
        for folder in sorted(item for item in eval_root.iterdir() if item.is_dir()):
            metrics_path = folder / "metrics.json"
            if not metrics_path.is_file():
                continue
            try:
                metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            evaluations.append({"name": folder.name, **metrics})
    validation_status = "not_run"
    validation_path = path / "validation_report.json"
    if validation_path.is_file():
        try:
            validation = json.loads(validation_path.read_text(encoding="utf-8"))
            validation_status = "passed" if validation.get("ok") is True else "failed"
        except (OSError, json.JSONDecodeError):
            validation_status = "failed"
    config = manifest.get("config", {})
    grammar_profile = config.get("grammar_profile", manifest.get("grammar_profile", "legacy_v1"))
    target_capabilities = set(config.get("target_capabilities", []))
    patterns = set(config.get("patterns", []))
    if grammar_profile == "industrial_dense_v3":
        profile_label = JUDGE_CONFIGS["industrial_dense_v3"]["label"]
    elif "nested_network" in patterns and "compositional_logic" in target_capabilities:
        profile_label = JUDGE_CONFIGS["nested_composition"]["label"]
    elif {"crossing_junction_discrimination", "multi_hop_connectivity"} <= target_capabilities:
        profile_label = JUDGE_CONFIGS["capability_image_showcase"]["label"]
    else:
        profile_label = grammar_profile
    return {
        "name": path.name,
        "created_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes"),
        "task_count": manifest.get("counts", {}).get(
            "accepted", manifest.get("counts", {}).get("tasks", 0)
        ),
        "seed": manifest.get("config", {}).get("seed", manifest.get("seed")),
        "profile": profile_label,
        "grammar_profile": grammar_profile,
        "has_validation": validation_status == "passed",
        "validation_status": validation_status,
        "has_report": (path / "report" / "index.html").is_file(),
        "evaluations": evaluations,
    }


def _run_ready(path: Path) -> bool:
    """Only expose runs after generation, validation, and report creation finish."""
    return all(
        candidate.is_file()
        for candidate in (
            path / "manifest.json",
            path / "tasks.jsonl",
            path / "validation_report.json",
            path / "report" / "index.html",
        )
    )


def _generation_attempt_budget(config_metadata: dict[str, Any], count: int) -> int:
    """Scale the retry budget with batch size while preserving each profile's floor."""
    return max(config_metadata["base_max_attempts"], count * 4)


def _provider_status() -> dict[str, Any]:
    openai_model = os.environ.get("OPENAI_MODEL", "").strip()
    if openai_model not in OPENAI_MODELS:
        openai_model = next(iter(OPENAI_MODELS))
    gemini_model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    return {
        "openai_configured": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
        "gemini_configured": bool(
            (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")).strip()
        ),
        "openai_model": openai_model,
        "gemini_model": gemini_model,
        "sample_status": _sample_status,
        "models": [
            {
                "provider": "gemini",
                "id": model,
                "label": f"{model} · free tier if eligible",
                "available": bool(
                    (
                        os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
                    ).strip()
                ),
            }
            for model in GEMINI_MODELS
        ]
        + [
            {
                "provider": "openai",
                "id": model,
                "label": f"{model} · paid",
                "available": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
            }
            for model in OPENAI_MODELS
        ],
    }


def _job(operation: str, run_name: str, fn: Any) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _jobs_lock:
        _jobs[job_id] = {
            "id": job_id,
            "operation": operation,
            "run": run_name,
            "state": "queued",
            "message": "Queued",
            "started_at": datetime.now().isoformat(timespec="seconds"),
        }

    def work() -> None:
        with _jobs_lock:
            _jobs[job_id]["state"] = "running"
            _jobs[job_id]["message"] = "Working…"
        try:
            result = fn()
            with _jobs_lock:
                _jobs[job_id].update(state="complete", message="Complete", result=result)
        except Exception as exc:  # Surface backend diagnostics in the UI and console.
            with _jobs_lock:
                _jobs[job_id].update(
                    state="failed",
                    message=str(exc) or type(exc).__name__,
                    error_type=type(exc).__name__,
                )

    _executor.submit(work)
    return job_id


def _seed_judge_demo() -> None:
    """Create a validated, varied judge sample after boot if it is not already present."""
    global _sample_status
    try:
        with _runs_lock:
            run_path = _run_path("judge_compositional_demo")
            if _run_ready(run_path):
                _sample_status = "ready"
                return
            if run_path.exists():
                # This fixed path is reserved for the generated starter sample. A prior
                # interrupted boot must not leave a half-run that blocks the next boot.
                shutil.rmtree(run_path)
            _sample_status = "running"
            from pidfactory.cli import validate_impl
            from pidfactory.config import load_config
            from pidfactory.report import build_report
            from pidfactory.tasks import generate_run

            config_path = ROOT / "examples" / "nested_composition.yaml"
            cfg = load_config(config_path, seed=31012, count=2, output_dir=str(run_path))
            generated = generate_run(cfg, run_path)
            validation = validate_impl(run_path)
            if not validation.get("ok", True):
                raise RuntimeError("Judge sample failed saved-artifact validation.")
            build_report(run_path, eval_dirs=[])
            _sample_status = "ready"
            print(f"[studio] judge sample ready: {generated.manifest['counts']['accepted']} task")
    except Exception as exc:
        _sample_status = "failed"
        print(f"[studio] judge sample could not be prepared: {type(exc).__name__}")


class Handler(BaseHTTPRequestHandler):
    server_version = "PIDFactoryStudio/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[studio] {self.address_string()} {fmt % args}")

    def _send(
        self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8"
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 16_384:
            raise ValueError("Request is too large.")
        raw = self.rfile.read(length)
        value = json.loads(raw or b"{}")
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if path == "/api/status":
            self._send(200, _json_bytes(_provider_status()))
            return
        if path == "/api/configs":
            self._send(
                200,
                _json_bytes(
                    [{"id": config_id, **metadata} for config_id, metadata in JUDGE_CONFIGS.items()]
                ),
            )
            return
        if path == "/api/runs":
            RUNS.mkdir(exist_ok=True)
            data = [
                _run_summary(p)
                for p in sorted(RUNS.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True)
                if p.is_dir() and _run_ready(p)
            ]
            self._send(200, _json_bytes(data))
            return
        if path.startswith("/api/runs/") and "/tasks/" in path and path.endswith("/answer"):
            run_name, _, task_id = (
                path.removeprefix("/api/runs/").removesuffix("/answer").partition("/tasks/")
            )
            try:
                run_path = _run_path(run_name)
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", task_id):
                    raise ValueError("Invalid task id.")
                from pidfactory.tasks import load_tasks

                task = next(
                    (item for item in load_tasks(run_path) if item.task_id == task_id), None
                )
                if task is None:
                    self._send(404, _json_bytes({"error": "Task not found."}))
                else:
                    self._send(
                        200,
                        _json_bytes(
                            {
                                "answer": task.answer,
                                "answer_type": task.answer_type,
                                "solution": task.solution,
                            }
                        ),
                    )
            except Exception as exc:
                self._send(400, _json_bytes({"error": str(exc)}))
            return
        if path.startswith("/api/runs/") and path.endswith("/tasks"):
            run_name = path.removeprefix("/api/runs/").removesuffix("/tasks").strip("/")
            try:
                run_path = _run_path(run_name)
                from pidfactory.tasks import load_tasks

                tasks = load_tasks(run_path)
                evaluations_by_task: dict[str, list[dict[str, Any]]] = {}
                evaluation_root = run_path / "evaluations"
                if evaluation_root.is_dir():
                    for evaluation_dir in sorted(
                        (item for item in evaluation_root.iterdir() if item.is_dir()),
                        key=lambda item: item.name,
                    ):
                        response_path = evaluation_dir / "responses.jsonl"
                        if not response_path.is_file():
                            continue
                        try:
                            response_rows = [
                                json.loads(line)
                                for line in response_path.read_text(encoding="utf-8").splitlines()
                                if line.strip()
                            ]
                        except (OSError, json.JSONDecodeError):
                            continue
                        for result in response_rows:
                            if not isinstance(result, dict):
                                continue
                            task_id = result.get("task_id")
                            if isinstance(task_id, str):
                                evaluations_by_task.setdefault(task_id, []).append(
                                    {
                                        "model": result.get("model", "Unknown model"),
                                        "state": result.get("state", "unknown"),
                                        "answer": result.get("parsed_answer"),
                                        "latency_ms": result.get("latency_ms"),
                                        "token_usage": result.get("token_usage", {}),
                                        "estimated_cost_usd": result.get("estimated_cost_usd"),
                                    }
                                )
                rows = []
                for task in tasks:
                    image_path = (run_path / task.image_ref).resolve()
                    if run_path.resolve() not in image_path.parents or not image_path.is_file():
                        continue
                    rows.append(
                        {
                            "task_id": task.task_id,
                            "question": task.question,
                            "family": str(task.question_family),
                            "capabilities": task.capability_ids,
                            "difficulty": task.difficulty,
                            "complexity": task.provenance.get("complexity", {}),
                            "image": f"/files/runs/{run_name}/{task.image_ref.replace(chr(92), '/')}",
                            "graph_hash": str(task.provenance.get("graph_hash", ""))[:12],
                            "evaluations": evaluations_by_task.get(task.task_id, []),
                        }
                    )
                self._send(200, _json_bytes(rows))
            except Exception as exc:
                self._send(400, _json_bytes({"error": str(exc)}))
            return
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            with _jobs_lock:
                job = _jobs.get(job_id)
            self._send(200 if job else 404, _json_bytes(job or {"error": "Job not found"}))
            return
        if path.startswith("/files/"):
            relative = Path(path.removeprefix("/files/"))
            target = (ROOT / relative).resolve()
            safe_asset = (
                len(relative.parts) >= 4
                and relative.parts[0] == "runs"
                and relative.parts[2] in {"images", "diagrams"}
                and target.suffix.lower() in {".png", ".svg"}
            )
            if not safe_asset or ROOT.resolve() not in target.parents or not target.is_file():
                self._send(404, b"Not found", "text/plain; charset=utf-8")
                return
            mime_by_suffix = {
                ".png": "image/png",
                ".svg": "image/svg+xml",
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
            }
            mime = mime_by_suffix.get(target.suffix.lower(), "application/octet-stream")
            self._send(200, target.read_bytes(), mime)
            return
        if path in {"/", "/index.html"}:
            self._send(200, (STUDIO / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path.startswith("/studio/"):
            target = (STUDIO / path.removeprefix("/studio/")).resolve()
            if STUDIO.resolve() not in target.parents or not target.is_file():
                self._send(404, b"Not found", "text/plain; charset=utf-8")
                return
            mime = (
                "text/css; charset=utf-8"
                if target.suffix == ".css"
                else "text/javascript; charset=utf-8"
            )
            self._send(200, target.read_bytes(), mime)
            return
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        forwarded_for = self.headers.get("X-Forwarded-For", "")
        client_ip = (
            forwarded_for.split(",")[-1].strip() if forwarded_for else self.client_address[0]
        )
        now = datetime.now().timestamp()
        if len(_request_times) > 2048:
            _request_times.clear()
        recent = [stamp for stamp in _request_times.get(client_ip, []) if now - stamp < 60]
        if len(recent) >= 12:
            self._send(
                429, _json_bytes({"error": "Too many requests. Wait a minute and try again."})
            )
            return
        recent.append(now)
        _request_times[client_ip] = recent
        try:
            data = self._body()
            if self.path == "/api/generate":
                config_id = str(data.get("config", "config"))
                config_metadata = JUDGE_CONFIGS.get(config_id)
                if config_metadata is None:
                    raise ValueError("Choose one of the judge benchmark profiles.")
                config_path = ROOT / "examples" / f"{config_id}.yaml"
                if not config_path.is_file():
                    raise ValueError("The selected judge profile is not installed.")
                seed = int(data.get("seed", 42))
                count = int(data.get("count", config_metadata["default_count"]))
                if seed < 0 or count < 1 or count > config_metadata["max_count"]:
                    raise ValueError(
                        f"For {config_metadata['label']}, choose 1 to {config_metadata['max_count']} tasks."
                    )
                run_name = str(
                    data.get("run_name") or f"studio_{datetime.now():%Y%m%d_%H%M%S}_s{seed}"
                )
                output = _run_path(run_name)
                if output.exists():
                    raise ValueError(f"runs/{run_name} already exists. Choose another run name.")
                if not _runs_lock.acquire(blocking=False):
                    self._send(
                        409,
                        _json_bytes(
                            {"error": "The starter sample or another run is still generating. Try again shortly."}
                        ),
                    )
                    return

                def generate() -> dict[str, Any]:
                    try:
                        from pidfactory.cli import validate_impl
                        from pidfactory.config import load_config
                        from pidfactory.report import build_report
                        from pidfactory.tasks import generate_run

                        cfg = load_config(
                            config_path,
                            seed=seed,
                            count=count,
                            max_attempts=_generation_attempt_budget(config_metadata, count),
                            output_dir=str(output),
                        )
                        result = generate_run(cfg, output)
                        validation = validate_impl(output)
                        build_report(output, eval_dirs=[])
                        return {
                            "accepted": result.manifest["counts"]["accepted"],
                            "attempts": result.manifest["counts"]["attempts"],
                            "validated": validation.get("ok") is True,
                            "family_counts": result.manifest["counts"].get("family_counts", {}),
                            "run": run_name,
                        }
                    finally:
                        _runs_lock.release()

                job_id = _job("Generate diagrams + questions", run_name, generate)
                self._send(202, _json_bytes({"job_id": job_id, "run": run_name}))
                return
            if self.path in {"/api/validate", "/api/evaluate", "/api/evaluate-model"}:
                run_name = str(data.get("run", ""))
                run_path = _run_path(run_name)
                if not (run_path / "manifest.json").is_file():
                    raise ValueError("Select a run with a manifest first.")
                operation = (
                    "Validate saved artifacts"
                    if self.path == "/api/validate"
                    else "Mock evaluation"
                )
                if self.path == "/api/evaluate-model":
                    provider = str(data.get("provider", ""))
                    if provider not in {"openai", "gemini"}:
                        raise ValueError("Choose OpenAI or Gemini.")
                    count = int(data.get("count", 1))
                    if count < 1 or count > 5:
                        raise ValueError("Live evaluations are limited to 5 tasks per request.")
                    model = str(data.get("model", ""))
                    allowed_models = OPENAI_MODELS if provider == "openai" else GEMINI_MODELS
                    if model not in allowed_models:
                        raise ValueError("Choose a supported model from the list.")
                    supplied_key = str(data.get("api_key", "")).strip()
                    if len(supplied_key) > 512 or any(ord(char) < 32 for char in supplied_key):
                        raise ValueError("The supplied API key is invalid.")
                    server_key = (
                        os.environ.get("OPENAI_API_KEY", "")
                        if provider == "openai"
                        else (
                            os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
                        )
                    )
                    if not (supplied_key or server_key.strip()):
                        raise ValueError(
                            f"{provider.upper()} is unavailable. Add an optional key in AI settings or ask the owner to configure the server."
                        )
                    operation = f"{provider.upper()} evaluation"

                def inspect_run() -> dict[str, Any]:
                    from pidfactory.cli import validate_impl
                    from pidfactory.evaluate import MockAdapter, evaluate_tasks
                    from pidfactory.report import build_report
                    from pidfactory.tasks import load_tasks

                    if self.path == "/api/validate":
                        result = validate_impl(run_path)
                    elif self.path == "/api/evaluate":
                        eval_path = (
                            run_path / "evaluations" / f"studio_mock_{datetime.now():%Y%m%d_%H%M%S}"
                        )
                        result = evaluate_tasks(
                            load_tasks(run_path),
                            out_dir=eval_path,
                            adapter=MockAdapter(),
                            run_dir=run_path,
                        ).metrics
                    else:
                        from pidfactory.cloud_vlm import (
                            GeminiGenerateContentAdapter,
                            OpenAIResponsesAdapter,
                        )
                        from pidfactory.tasks import load_tasks

                        tasks = load_tasks(run_path)[:count]
                        eval_path = (
                            run_path
                            / "evaluations"
                            / f"studio_{provider}_{datetime.now():%Y%m%d_%H%M%S}"
                        )
                        prices = (OPENAI_MODELS if provider == "openai" else GEMINI_MODELS)[model]
                        api_key = supplied_key or (
                            os.environ.get("OPENAI_API_KEY", "")
                            if provider == "openai"
                            else (
                                os.environ.get("GEMINI_API_KEY")
                                or os.environ.get("GOOGLE_API_KEY", "")
                            )
                        )
                        if provider == "openai":
                            max_tokens = 1024
                            adapter = OpenAIResponsesAdapter(
                                model=model,
                                api_key=api_key,
                                allow_network=True,
                                allow_spend=True,
                                max_usd=MAX_LIVE_EVALUATION_USD,
                                request_timeout=120,
                                max_tokens=max_tokens,
                                input_price_per_million=prices[0],
                                output_price_per_million=prices[1],
                            )
                            result = evaluate_tasks(
                                tasks,
                                out_dir=eval_path,
                                adapter=adapter,
                                run_dir=run_path,
                                max_usd=MAX_LIVE_EVALUATION_USD,
                                include_pairs=False,
                                total_timeout_seconds=600,
                            ).metrics
                        else:
                            max_tokens = 256
                            adapter = GeminiGenerateContentAdapter(
                                model=model,
                                api_key=api_key,
                                allow_network=True,
                                allow_spend=True,
                                max_usd=MAX_LIVE_EVALUATION_USD,
                                request_timeout=120,
                                max_tokens=max_tokens,
                                input_price_per_million=prices[0],
                                output_price_per_million=prices[1],
                            )
                            result = evaluate_tasks(
                                tasks,
                                out_dir=eval_path,
                                adapter=adapter,
                                run_dir=run_path,
                                max_usd=MAX_LIVE_EVALUATION_USD,
                                include_pairs=False,
                                total_timeout_seconds=600,
                            ).metrics
                    eval_root = run_path / "evaluations"
                    eval_dirs = (
                        sorted(path for path in eval_root.iterdir() if path.is_dir())
                        if eval_root.is_dir()
                        else []
                    )
                    report_path = build_report(run_path, eval_dirs=eval_dirs)
                    return {"result": result, "report": str(report_path.relative_to(ROOT))}

                job_id = _job(operation, run_name, inspect_run)
                self._send(202, _json_bytes({"job_id": job_id, "run": run_name}))
                return
            self._send(404, _json_bytes({"error": "Unknown endpoint"}))
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send(400, _json_bytes({"error": str(exc)}))
        except Exception as exc:
            self._send(500, _json_bytes({"error": str(exc) or type(exc).__name__}))


def main() -> None:
    RUNS.mkdir(exist_ok=True)
    threading.Thread(target=_seed_judge_demo, name="pidfactory-judge-demo", daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"PIDFactory Studio is ready at http://{HOST}:{PORT}")
    print("Cloud inference uses server-side environment credentials and bounded requests.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping PIDFactory Studio")
    finally:
        server.server_close()
        _executor.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()

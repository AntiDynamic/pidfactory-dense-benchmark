#!/usr/bin/env python3
"""Launch the local PIDFactory control panel."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
STUDIO = ROOT / "studio"
PORT = int(os.environ.get("PORT", "8765"))
HOST = os.environ.get("STUDIO_HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pidfactory-studio")
_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()
_runs_lock = threading.Lock()
_provider_keys: dict[str, str] = {}
_provider_keys_lock = threading.Lock()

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
    return {
        "name": path.name,
        "created_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes"),
        "task_count": manifest.get("counts", {}).get(
            "accepted", manifest.get("counts", {}).get("tasks", 0)
        ),
        "seed": manifest.get("config", {}).get("seed", manifest.get("seed")),
        "profile": manifest.get("config", {}).get(
            "grammar_profile", manifest.get("grammar_profile", "legacy_v1")
        ),
        "has_validation": (path / "validation_report.json").is_file(),
        "has_report": (path / "report" / "index.html").is_file(),
        "evaluations": evaluations,
    }


def _provider_status() -> dict[str, Any]:
    with _provider_keys_lock:
        session_keys = dict(_provider_keys)
    openai_env = os.environ.get("OPENAI_API_KEY", "").strip()
    gemini_env = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")).strip()
    return {
        "auth_required": bool(os.environ.get("STUDIO_ACCESS_TOKEN")),
        "openai_configured": bool(session_keys.get("openai") or openai_env),
        "gemini_configured": bool(session_keys.get("gemini") or gemini_env),
        "openai_key_source": "session"
        if session_keys.get("openai")
        else "server"
        if openai_env
        else "",
        "gemini_key_source": "session"
        if session_keys.get("gemini")
        else "server"
        if gemini_env
        else "",
        "openai_model": os.environ.get("OPENAI_MODEL", "gpt-5.5"),
        "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-3.1-pro-preview"),
    }


def _provider_key(provider: str) -> str:
    with _provider_keys_lock:
        session_key = _provider_keys.get(provider, "")
    if session_key:
        return session_key
    if provider == "openai":
        return os.environ.get("OPENAI_API_KEY", "")
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")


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

    def _authorized(self) -> bool:
        expected = os.environ.get("STUDIO_ACCESS_TOKEN", "")
        if not expected:
            return True
        supplied = self.headers.get("Authorization", "")
        return supplied == f"Bearer {expected}"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return
        if path == "/api/status":
            self._send(200, _json_bytes(_provider_status()))
            return
        if path == "/api/configs":
            configs = sorted((ROOT / "examples").glob("*.yaml"))
            self._send(
                200,
                _json_bytes([{"id": p.stem, "path": str(p.relative_to(ROOT))} for p in configs]),
            )
            return
        if path == "/api/runs":
            RUNS.mkdir(exist_ok=True)
            data = [
                _run_summary(p)
                for p in sorted(RUNS.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True)
                if p.is_dir() and (p / "manifest.json").is_file()
            ]
            self._send(200, _json_bytes(data))
            return
        if path.startswith("/api/runs/") and path.endswith("/tasks"):
            run_name = path.removeprefix("/api/runs/").removesuffix("/tasks").strip("/")
            try:
                run_path = _run_path(run_name)
                from pidfactory.tasks import load_tasks

                tasks = load_tasks(run_path)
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
                            "difficulty": task.difficulty,
                            "image": f"/files/runs/{run_name}/{task.image_ref.replace(chr(92), '/')}",
                            "graph_hash": str(task.provenance.get("graph_hash", ""))[:12],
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
        if not self._authorized():
            self._send(401, _json_bytes({"error": "Enter the workspace access code to continue."}))
            return
        try:
            data = self._body()
            if self.path == "/api/generate":
                config_id = str(data.get("config", "config"))
                if not re.fullmatch(r"[A-Za-z0-9_-]+", config_id):
                    raise ValueError("Choose a listed example config.")
                config_path = ROOT / "examples" / f"{config_id}.yaml"
                if not config_path.is_file():
                    raise ValueError("Choose a listed example config.")
                seed = int(data.get("seed", 42))
                count = int(data.get("count", 12))
                if seed < 0 or count < 1 or count > 50:
                    raise ValueError("Seed must be non-negative and count must be from 1 to 50.")
                run_name = str(
                    data.get("run_name") or f"studio_{datetime.now():%Y%m%d_%H%M%S}_s{seed}"
                )
                output = _run_path(run_name)
                if output.exists():
                    raise ValueError(f"runs/{run_name} already exists. Choose another run name.")
                if not _runs_lock.acquire(blocking=False):
                    raise ValueError("Another generation run is starting. Try again in a moment.")

                def generate() -> dict[str, Any]:
                    try:
                        from pidfactory.cli import validate_impl
                        from pidfactory.config import load_config
                        from pidfactory.report import build_report
                        from pidfactory.tasks import generate_run

                        cfg = load_config(
                            config_path, seed=seed, count=count, output_dir=str(output)
                        )
                        result = generate_run(cfg, output)
                        validation = validate_impl(output)
                        build_report(output, eval_dirs=[])
                        return {
                            "accepted": result.manifest["counts"]["accepted"],
                            "attempts": result.manifest["counts"]["attempts"],
                            "validated": validation.get("ok", True),
                            "run": run_name,
                        }
                    finally:
                        _runs_lock.release()

                job_id = _job("Generate diagrams + questions", run_name, generate)
                self._send(202, _json_bytes({"job_id": job_id, "run": run_name}))
                return
            if self.path == "/api/provider-key":
                if not os.environ.get("STUDIO_ACCESS_TOKEN"):
                    self._send(
                        403,
                        _json_bytes(
                            {
                                "error": "Provider key entry requires a configured workspace access code."
                            }
                        ),
                    )
                    return
                provider = str(data.get("provider", ""))
                if provider not in {"openai", "gemini"}:
                    raise ValueError("Choose OpenAI or Gemini.")
                with _provider_keys_lock:
                    if data.get("remove") is True:
                        _provider_keys.pop(provider, None)
                        message = "Temporary key removed."
                    else:
                        key = data.get("key")
                        if not isinstance(key, str) or not key.strip() or len(key) > 8192:
                            raise ValueError(
                                "Enter a valid provider key (maximum 8192 characters)."
                            )
                        _provider_keys[provider] = key.strip()
                        message = "Temporary key saved in server memory."
                self._send(200, _json_bytes({"message": message, "status": _provider_status()}))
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
                    count = int(data.get("count", 5))
                    if count < 1 or count > 10:
                        raise ValueError("Cloud evaluations are limited to 10 tasks per run.")
                    available = _provider_status()[f"{provider}_configured"]
                    if not available:
                        raise ValueError(
                            f"{provider.upper()} credentials are not configured on the server."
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
                        if provider == "openai":
                            model = os.environ.get("OPENAI_MODEL", "gpt-5.5")
                            adapter = OpenAIResponsesAdapter(
                                model=model,
                                api_key=_provider_key(provider),
                                allow_network=True,
                                allow_spend=True,
                                max_usd=2.0,
                                request_timeout=120,
                                max_tokens=128,
                            )
                            result = evaluate_tasks(
                                tasks,
                                out_dir=eval_path,
                                adapter=adapter,
                                run_dir=run_path,
                                max_usd=2.0,
                                include_pairs=False,
                                total_timeout_seconds=600,
                            ).metrics
                        else:
                            key = _provider_key(provider)
                            model = os.environ.get("GEMINI_MODEL", "gemini-3.1-pro-preview")
                            adapter = GeminiGenerateContentAdapter(
                                model=model,
                                api_key=key,
                                allow_network=True,
                                allow_spend=True,
                                max_usd=2.0,
                                request_timeout=120,
                                max_tokens=128,
                            )
                            result = evaluate_tasks(
                                tasks,
                                out_dir=eval_path,
                                adapter=adapter,
                                run_dir=run_path,
                                max_usd=2.0,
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

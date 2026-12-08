"""Build a self-contained Colab CLI script with a private-repository-safe input ZIP."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _verified_package(package_dir: Path) -> bytes:
    manifest_bytes = (package_dir / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    request_bytes = (package_dir / "requests.jsonl").read_bytes()
    if _sha256(request_bytes) != manifest["requests_sha256"]:
        raise ValueError("package request hash does not match manifest")
    rows = [json.loads(line) for line in request_bytes.splitlines() if line]
    for row in rows:
        request = dict(row)
        expected_hash = request.pop("request_sha256")
        request["request_sha256"] = ""
        canonical = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        if _sha256(canonical) != expected_hash:
            raise ValueError(f"request hash mismatch: {row['request_id']}")
        image = row.get("image")
        if image:
            rel = PurePosixPath(image)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"unsafe image path: {image}")
            image_bytes = (package_dir / Path(*rel.parts)).read_bytes()
            if _sha256(image_bytes) != row["image_sha256"]:
                raise ValueError(f"image hash mismatch: {row['request_id']}")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
        zipped.writestr("manifest.json", manifest_bytes)
        zipped.writestr("requests.jsonl", request_bytes)
        for image in sorted({row["image"] for row in rows if row.get("image")}):
            zipped.write(package_dir / image, image)
    return archive.getvalue()


def build_script(
    runner_path: Path,
    package_dir: Path,
    output_path: Path,
    source_commit: str,
    allow_cpu: bool,
    limit: int = 0,
    max_new_tokens: int = 64,
) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", source_commit):
        raise ValueError("source commit must be a commit hash, ref name, or uploaded-package")
    runner_source = runner_path.read_text(encoding="utf-8")
    marker = 'if __name__ == "__main__":'
    if marker not in runner_source:
        raise ValueError("runner entry point not found")
    runner_body = runner_source.rsplit(marker, 1)[0]
    package_b64 = base64.b64encode(_verified_package(package_dir)).decode("ascii")
    setup: dict[str, Any] = {
        "PIDFACTORY_PACKAGE_ZIP": "/content/pidfactory_input_package.zip",
        "PIDFACTORY_PACKAGE_DIR": "/content/pidfactory_embedded_package",
        "PIDFACTORY_OUTPUT": "/content/pidfactory_predictions.jsonl",
        "PIDFACTORY_REF": source_commit,
    }
    if allow_cpu:
        setup["PIDFACTORY_ALLOW_CPU"] = "1"
    if limit < 0:
        raise ValueError("limit cannot be negative")
    if max_new_tokens <= 0:
        raise ValueError("max_new_tokens must be positive")
    setup["PIDFACTORY_MAX_NEW_TOKENS"] = str(max_new_tokens)
    if limit:
        setup["PIDFACTORY_LIMIT"] = str(limit)
    env_lines = "\n".join(f"os.environ[{key!r}] = {value!r}" for key, value in setup.items())
    inline = (
        "\nimport base64 as _pidfactory_b64\n"
        "from pathlib import Path as _pidfactory_Path\n"
        "import os\n"
        f"_pidfactory_Path({setup['PIDFACTORY_PACKAGE_ZIP']!r}).write_bytes("
        f"_pidfactory_b64.b64decode({package_b64!r}))\n"
        f"{env_lines}\n"
        "\n_install_runtime()\nmain()\n"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(runner_body + inline, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-cpu", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--max-new-tokens", type=int, default=64)
    args = parser.parse_args()
    build_script(
        args.runner,
        args.package,
        args.out,
        args.source_commit,
        args.allow_cpu,
        args.limit,
        args.max_new_tokens,
    )
    print(
        json.dumps(
            {
                "output_script": str(args.out),
                "script_bytes": args.out.stat().st_size,
                "package_requests_sha256": json.loads((args.package / "manifest.json").read_text())[
                    "requests_sha256"
                ],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

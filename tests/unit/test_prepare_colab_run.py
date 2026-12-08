import hashlib
import json
import zipfile
from pathlib import Path

from scripts.prepare_colab_run import _verified_package, build_script


def test_colab_bundle_includes_only_hash_verified_answer_free_files(tmp_path: Path) -> None:
    package = tmp_path / "package"
    (package / "images").mkdir(parents=True)
    image = b"png-bytes"
    image_hash = hashlib.sha256(image).hexdigest()
    (package / "images" / "task.png").write_bytes(image)
    request = {
        "request_id": "r1",
        "task_id": "t1",
        "image": "images/task.png",
        "image_sha256": image_hash,
    }
    request["request_sha256"] = ""
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    request["request_sha256"] = hashlib.sha256(canonical).hexdigest()
    request_bytes = (json.dumps(request, sort_keys=True) + "\n").encode()
    manifest = {"requests_sha256": hashlib.sha256(request_bytes).hexdigest()}
    (package / "requests.jsonl").write_bytes(request_bytes)
    (package / "manifest.json").write_text(json.dumps(manifest))

    archive_bytes = _verified_package(package)
    with zipfile.ZipFile(__import__("io").BytesIO(archive_bytes)) as archive:
        assert set(archive.namelist()) == {"manifest.json", "requests.jsonl", "images/task.png"}
        assert archive.read("images/task.png") == image


def test_colab_bundle_rejects_changed_image_bytes(tmp_path: Path) -> None:
    package = tmp_path / "package"
    (package / "images").mkdir(parents=True)
    (package / "images" / "task.png").write_bytes(b"changed")
    row = {
        "request_id": "r1",
        "task_id": "t1",
        "image": "images/task.png",
        "image_sha256": "wrong",
        "request_sha256": "",
    }
    row["request_sha256"] = hashlib.sha256(
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    request_bytes = (json.dumps(row, sort_keys=True) + "\n").encode()
    (package / "requests.jsonl").write_bytes(request_bytes)
    (package / "manifest.json").write_text(
        json.dumps({"requests_sha256": hashlib.sha256(request_bytes).hexdigest()})
    )

    try:
        _verified_package(package)
    except ValueError as error:
        assert "image hash mismatch" in str(error)
    else:
        raise AssertionError("changed image must fail package verification")


def test_builder_embeds_package_without_owner_key(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    request = {"request_id": "r1", "request_sha256": ""}
    request["request_sha256"] = hashlib.sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    request_bytes = (json.dumps(request, sort_keys=True) + "\n").encode()
    (package / "requests.jsonl").write_bytes(request_bytes)
    (package / "manifest.json").write_text(
        json.dumps({"requests_sha256": hashlib.sha256(request_bytes).hexdigest()})
    )
    runner = tmp_path / "runner.py"
    runner.write_text(
        'from __future__ import annotations\n\ndef _install_runtime(): pass\n\ndef main(): pass\n\nif __name__ == "__main__":\n    main()\n'
    )
    output = tmp_path / "embedded.py"

    build_script(runner, package, output, "abc123", allow_cpu=True)

    contents = output.read_text()
    assert "owner" not in contents.casefold()
    assert "PIDFACTORY_ALLOW_CPU" in contents
    assert "PIDFACTORY_MAX_NEW_TOKENS" in contents
    assert "_install_runtime()" in contents

#!/usr/bin/env python3
"""Build the private, answer-free request bundle used by the Kaggle worker."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "docs/evidence/diagnostic_v3_2026-12-01/family_inference_inputs_v1"
OUTPUT = ROOT / "runs/kaggle_multimodel_smoke_v1/dataset/family_eval_colab_bundle_v1.zip"
INCLUDED = (
    (PACKAGE, "family_inference_inputs_v1"),
    (ROOT / "scripts/run_qwen3vl_family_eval.py", "scripts/run_qwen3vl_family_eval.py"),
    (ROOT / "scripts/run_multimodel_family_eval.py", "scripts/run_multimodel_family_eval.py"),
    (ROOT / "src/pidfactory/image_tiling.py", "src/pidfactory/image_tiling.py"),
    (ROOT / "src/pidfactory/model_registry.py", "src/pidfactory/model_registry.py"),
)
FORBIDDEN_NAMES = {"owner_key.json", "answer_key.json", "private_reviewer_map.json"}


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    members: list[tuple[Path, str]] = []
    for source, archive_prefix in INCLUDED:
        if not source.exists():
            raise FileNotFoundError(source)
        if source.is_dir():
            members.extend(
                (path, f"{archive_prefix}/{path.relative_to(source).as_posix()}")
                for path in sorted(source.rglob("*"))
                if path.is_file()
            )
        else:
            members.append((source, archive_prefix))
    forbidden = [name for _, name in members if Path(name).name in FORBIDDEN_NAMES]
    if forbidden:
        raise ValueError(f"private answer material is forbidden in the bundle: {forbidden}")
    with ZipFile(OUTPUT, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path, archive_name in sorted(members, key=lambda item: item[1]):
            info = ZipInfo(archive_name, date_time=(2026, 12, 2, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    print(json.dumps({"bundle": str(OUTPUT), "sha256": digest, "files": len(members)}, indent=2))


if __name__ == "__main__":
    main()

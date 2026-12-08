"""Extract and verify the answer-free Colab workload using a path allowlist."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

archive_path = Path("/content/primary64_model_inputs.zip")
target = Path("/content/primary64")
if target.exists():
    raise FileExistsError(f"refusing to overwrite {target}")
with zipfile.ZipFile(archive_path) as archive:
    members = archive.namelist()
    if any(Path(member).is_absolute() or ".." in Path(member).parts for member in members):
        raise ValueError("unsafe archive path")
    archive.extractall(target)
manifest = json.loads((target / "manifest.json").read_text())
requests = (target / "requests.jsonl").read_bytes()
if hashlib.sha256(requests).hexdigest() != manifest["requests_sha256"]:
    raise ValueError("request manifest hash mismatch")
rows = [json.loads(line) for line in requests.decode().splitlines()]
for row in rows:
    image = target / row["image"]
    if hashlib.sha256(image.read_bytes()).hexdigest() != row["image_sha256"]:
        raise ValueError(f"image hash mismatch: {row['request_id']}")
print(
    json.dumps(
        {
            "package": str(target),
            "requests": len(rows),
            "verified_images": len(rows),
            "sha256": manifest["requests_sha256"],
        }
    )
)

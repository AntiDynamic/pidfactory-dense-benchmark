"""Read-only hardware probe for a newly allocated CPU Colab session."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

total_memory = None
available_memory = None
try:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            total_memory = int(line.split()[1]) * 1024
        elif line.startswith("MemAvailable:"):
            available_memory = int(line.split()[1]) * 1024
except OSError:
    pass
report = {
    "cpu_count": os.cpu_count(),
    "total_memory_bytes": total_memory,
    "available_memory_bytes": available_memory,
    "torch_installed": importlib.util.find_spec("torch") is not None,
    "transformers_installed": importlib.util.find_spec("transformers") is not None,
}
if report["torch_installed"]:
    torch_module = importlib.import_module("torch")
    report["torch_version"] = torch_module.__version__
    report["cuda_available"] = torch_module.cuda.is_available()
print(json.dumps(report, sort_keys=True))

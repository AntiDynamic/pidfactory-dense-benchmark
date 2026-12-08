"""Emit GPU/runtime facts when invoked via ``colab run --gpu T4``."""

from __future__ import annotations

import json
import platform


def main() -> None:
    try:
        import torch
    except ImportError as error:
        print(json.dumps({"gpu_available": False, "error": str(error)}))
        raise SystemExit(2) from error
    devices = []
    if torch.cuda.is_available():
        for index in range(torch.cuda.device_count()):
            props = torch.cuda.get_device_properties(index)
            devices.append(
                {
                    "index": index,
                    "name": props.name,
                    "total_memory_bytes": props.total_memory,
                    "compute_capability": [props.major, props.minor],
                }
            )
    print(
        json.dumps(
            {
                "gpu_available": torch.cuda.is_available(),
                "devices": devices,
                "torch_version": torch.__version__,
                "cuda_version": torch.version.cuda,
                "python_version": platform.python_version(),
            },
            sort_keys=True,
        ),
        flush=True,
    )
    if not devices:
        raise SystemExit(3)


if __name__ == "__main__":
    main()

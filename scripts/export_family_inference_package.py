"""Export answer-key-free model packages from a validated family showcase."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pidfactory.family_package import (
    export_intervention_family_packages,
    verify_intervention_family_package,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Family showcase root")
    parser.add_argument("--out", type=Path, required=True, help="New model-input package root")
    parser.add_argument(
        "--owner-key", type=Path, required=True, help="Private answer mapping outside --out"
    )
    parser.add_argument("--seed", type=int, help="Optional deterministic shuffle seed")
    args = parser.parse_args()
    packages = export_intervention_family_packages(
        args.source,
        args.out,
        args.owner_key,
        shuffle_seed=args.seed,
    )
    report = [verify_intervention_family_package(item.package_dir) for item in packages]
    print(json.dumps({"packages": report, "owner_key": str(args.owner_key)}, indent=2))


if __name__ == "__main__":
    main()

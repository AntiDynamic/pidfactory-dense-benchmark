"""Score normalized prediction records using a private family owner key."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pidfactory.fingerprint_eval import score_exported_family_predictions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True, help="Normalized JSONL outputs")
    parser.add_argument(
        "--condition",
        choices=("image_question", "question_only", "graph_question"),
        required=True,
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    records = [
        json.loads(line)
        for line in args.predictions.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    report = score_exported_family_predictions(
        args.owner_key,
        records,
        input_condition=args.condition,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"out": str(args.out), "assigned_item_accuracy": report["assigned_item_accuracy"]}
        )
    )


if __name__ == "__main__":
    main()

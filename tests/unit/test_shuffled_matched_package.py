from __future__ import annotations

import json
from pathlib import Path

from scripts.prepare_colab_run import _verified_package
from scripts.prepare_matched_v2_shuffled_package import build


def test_matched_v2_shuffle_is_reproducible_opaque_and_scoring_ready(tmp_path: Path) -> None:
    source = Path("docs/evidence/response_collapse_matched_v2")
    owner_source = tmp_path / "synthetic-owner.json"
    package_a, package_b = tmp_path / "package-a", tmp_path / "package-b"
    owner_a, owner_b = tmp_path / "owner-a.json", tmp_path / "owner-b.json"

    # CI must not need the private answer key. Exercise ID remapping with a
    # synthetic owner map derived from the public request IDs and dummy answers.
    requests = [
        json.loads(line) for line in (source / "requests.jsonl").read_text().splitlines() if line
    ]
    task_ids = list(dict.fromkeys(row["task_id"] for row in requests))
    assert len(task_ids) == 32
    task_pairs = [task_ids[index : index + 2] for index in range(0, len(task_ids), 2)]
    synthetic_owner = {
        "private": True,
        "tasks": [
            {
                "task_id": task_id,
                "partner_task_id": pair[1 - offset],
                "pair_id": f"synthetic-pair-{pair_index}",
                "answer": "TEST_ONLY",
            }
            for pair_index, pair in enumerate(task_pairs)
            for offset, task_id in enumerate(pair)
        ],
        "pairs": [],
        "request_answer_mappings": [
            {"request_id": row["request_id"], "answer": "TEST_ONLY"} for row in requests
        ],
    }
    owner_source.write_text(json.dumps(synthetic_owner), encoding="utf-8")

    first = build(source, owner_source, package_a, owner_a, seed=7301)
    second = build(source, owner_source, package_b, owner_b, seed=7301)

    request_bytes = (package_a / "requests.jsonl").read_bytes()
    assert request_bytes == (package_b / "requests.jsonl").read_bytes()
    assert first["requests_sha256"] == second["requests_sha256"]
    assert first["request_id_order"] == second["request_id_order"]
    assert first["request_id_order"] != [
        json.loads(line)["request_id"]
        for line in (source / "requests.jsonl").read_text().splitlines()
    ]

    rows = [json.loads(line) for line in request_bytes.splitlines() if line]
    assert len(rows) == 64
    assert len({row["request_id"] for row in rows}) == 64
    assert all(row["request_id"].startswith("req-") for row in rows)
    assert all(row["task_id"].startswith("task-") for row in rows)
    assert all("answer" not in row and "pair_id" not in row for row in rows)
    assert _verified_package(package_a)

    private_owner = json.loads(owner_a.read_text())
    private_tasks = {row["task_id"] for row in private_owner["tasks"]}
    assert len(private_tasks) == 32
    assert all(row["partner_task_id"] in private_tasks for row in private_owner["tasks"])
    assert len(private_owner["request_answer_mappings"]) == 64

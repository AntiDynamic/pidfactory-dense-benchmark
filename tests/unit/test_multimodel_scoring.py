from __future__ import annotations

from scripts.score_multimodel_family_run import _relaxed_records


def test_relaxed_semantic_normalization_is_anchored_and_separate() -> None:
    records = [
        {
            "request_id": "plain_yes",
            "status": "invalid_response",
            "answer": None,
            "raw_response": "YES",
        },
        {
            "request_id": "plain_no",
            "status": "invalid_response",
            "answer": None,
            "raw_response": "no",
        },
        {
            "request_id": "bare_key",
            "status": "invalid_response",
            "answer": None,
            "raw_response": "{answer: true, confidence: 0.9}",
        },
        {
            "request_id": "prose",
            "status": "invalid_response",
            "answer": None,
            "raw_response": "I think the answer is yes.",
        },
    ]

    normalized = _relaxed_records(records)

    assert [(item["status"], item["answer"]) for item in normalized] == [
        ("ok", True),
        ("ok", False),
        ("ok", True),
        ("invalid_response", None),
    ]
    assert records[0]["status"] == "invalid_response"

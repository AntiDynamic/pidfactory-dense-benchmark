from __future__ import annotations

from scripts.analyze_family_model_outputs import semantic_boolean_records


def test_semantic_sensitivity_recovers_only_exact_quoted_booleans() -> None:
    records = [
        {
            "request_id": "a",
            "status": "invalid_response",
            "answer": None,
            "parsed_json": {"answer": "true"},
            "raw_response": '{"answer":"true"}',
        },
        {
            "request_id": "b",
            "status": "invalid_response",
            "answer": None,
            "parsed_json": {"answer": " false "},
            "raw_response": '{"answer":" false "}',
        },
        {
            "request_id": "c",
            "status": "invalid_response",
            "answer": None,
            "parsed_json": {"answer": "yes"},
            "raw_response": '{"answer":"yes"}',
        },
        {
            "request_id": "d",
            "status": "ok",
            "answer": True,
            "parsed_json": {"answer": True},
            "raw_response": '{"answer":true}',
        },
    ]

    normalized, recovered = semantic_boolean_records(records)

    assert recovered == 2
    assert [(row["status"], row["answer"]) for row in normalized] == [
        ("ok", True),
        ("ok", False),
        ("invalid_response", None),
        ("ok", True),
    ]
    assert normalized[0]["raw_response"] == records[0]["raw_response"]
    assert records[0]["status"] == "invalid_response"

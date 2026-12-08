import json
from pathlib import Path

from scripts.score_response_collapse_run import _response_classification, score_run


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_scoring_separates_strict_format_from_semantic_recovery(tmp_path: Path) -> None:
    requests = [
        {
            "request_id": "r-image",
            "task_id": "t1",
            "request_sha256": "sha-image",
            "evidence_representation": "image",
            "response_format": "boolean_json",
            "level": "direction",
            "choice_map": None,
            "question": "Is the arrow directed from source to target?",
            "image": "images/t1.png",
        },
        {
            "request_id": "r-text",
            "task_id": "t1",
            "request_sha256": "sha-text",
            "evidence_representation": "typed_graph_json",
            "response_format": "boolean_json",
            "level": "direction",
            "choice_map": None,
            "question": "Is the arrow directed from source to target?",
            "image": None,
        },
    ]
    raw = [
        {
            "request_id": "r-image",
            "request_sha256": "sha-image",
            "status": "invalid_response",
            "raw_response": '```json\n{"answer": true}\n```',
        },
        {
            "request_id": "r-text",
            "request_sha256": "sha-text",
            "status": "ok",
            "raw_response": '{"answer": true}',
        },
    ]
    key = {
        "request_answer_mappings": [
            {"request_id": "r-image", "answer": True},
            {"request_id": "r-text", "answer": True},
        ],
        "answers": [{"task_id": "t1", "answer": True}],
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, requests)
    _write_jsonl(raw_path, raw)
    key_path.write_text(json.dumps(key))

    scored, summary = score_run(requests_path, raw_path, key_path)

    assert [row["strict_correct_local_score_only"] for row in scored] == [False, True]
    assert [row["semantic_correct_local_score_only"] for row in scored] == [True, True]
    assert summary["overall"] == {
        "semantic_correct": 2,
        "semantic_answered": 2,
        "strict_correct": 1,
        "strict_valid": 1,
        "semantic_response_distribution": {"True": 2},
    }


def test_scoring_accepts_matched_v2_owner_key_task_schema(tmp_path: Path) -> None:
    request = {
        "request_id": "r-matched",
        "task_id": "m-1",
        "request_sha256": "matched-sha",
        "evidence_representation": "image",
        "response_format": "plain_yes_no",
        "level": "directed_route_reasoning",
        "choice_map": None,
        "question": "Can IN-1 reach OUT-1?",
        "image": "images/m-1.png",
    }
    raw = {
        "request_id": "r-matched",
        "request_sha256": "matched-sha",
        "status": "ok",
        "raw_response": "NO",
        "semantic_answer": False,
        "strict_answer": False,
    }
    owner = {
        "request_answer_mappings": [{"request_id": "r-matched", "answer": False}],
        "tasks": [{"task_id": "m-1", "answer": False}],
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, [request])
    _write_jsonl(raw_path, [raw])
    key_path.write_text(json.dumps(owner))

    scored, summary = score_run(requests_path, raw_path, key_path)

    assert scored[0]["reference_answer_local_score_only"] is False
    assert scored[0]["semantic_correct_local_score_only"] is True
    assert summary["overall"]["semantic_correct"] == 1


def test_scoring_preserves_missing_requests_and_rejects_wrong_fingerprint(tmp_path: Path) -> None:
    request = {
        "request_id": "r1",
        "task_id": "t1",
        "request_sha256": "expected",
        "evidence_representation": "image",
        "response_format": "boolean_json",
        "level": "direction",
        "choice_map": None,
        "question": "Is the arrow directed from source to target?",
        "image": "images/t1.png",
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, [request])
    _write_jsonl(raw_path, [])
    key_path.write_text(
        json.dumps(
            {
                "request_answer_mappings": [{"request_id": "r1", "answer": True}],
                "answers": [{"task_id": "t1", "answer": True}],
            }
        )
    )
    scored, summary = score_run(requests_path, raw_path, key_path)
    assert scored[0]["status"] == "missing"
    assert scored[0]["response_classification"] == "missing_output"
    assert summary["missing_count"] == 1

    _write_jsonl(raw_path, [{"request_id": "r1", "request_sha256": "wrong"}])
    try:
        score_run(requests_path, raw_path, key_path)
    except ValueError as error:
        assert "fingerprint mismatch" in str(error)
    else:
        raise AssertionError("expected mismatched request fingerprint to be rejected")


def test_infrastructure_error_never_gets_answer_credit_or_agreement(tmp_path: Path) -> None:
    requests = [
        {
            "request_id": "r-image",
            "task_id": "t1",
            "request_sha256": "sha-image",
            "evidence_representation": "image",
            "response_format": "plain_yes_no",
            "level": "reachability",
            "choice_map": None,
            "question": "Can A reach B?",
            "image": "images/t1.png",
        },
        {
            "request_id": "r-graph",
            "task_id": "t1",
            "request_sha256": "sha-graph",
            "evidence_representation": "typed_graph_json",
            "response_format": "plain_yes_no",
            "level": "reachability",
            "choice_map": None,
            "question": "Can A reach B?",
            "image": None,
        },
    ]
    raw = [
        {
            "request_id": "r-image",
            "request_sha256": "sha-image",
            "status": "ok",
            "raw_response": "YES",
        },
        {
            "request_id": "r-graph",
            "request_sha256": "sha-graph",
            "status": "request_error",
            "raw_response": "YES",
            "error": "transport failure",
        },
    ]
    key = {
        "request_answer_mappings": [
            {"request_id": "r-image", "answer": True},
            {"request_id": "r-graph", "answer": True},
        ],
        "answers": [{"task_id": "t1", "answer": True}],
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, requests)
    _write_jsonl(raw_path, raw)
    key_path.write_text(json.dumps(key))

    scored, summary = score_run(requests_path, raw_path, key_path)

    assert scored[1]["strict_answer"] is None
    assert scored[1]["semantic_answer"] is None
    assert scored[1]["semantic_correct_local_score_only"] is False
    assert scored[1]["response_classification"] == "infrastructure_failure"
    assert summary["overall"]["semantic_correct"] == 1
    assert summary["task_results"][0]["all_representations_agree"] is False
    assert summary["task_results"][0]["all_representations_correct"] is False
    assert summary["response_classification_counts"]["infrastructure_failure"] == 1


def test_scoring_distinguishes_budget_exhaustion_and_conflicting_answers(tmp_path: Path) -> None:
    requests = [
        {
            "request_id": "r-budget",
            "task_id": "t-budget",
            "request_sha256": "sha-budget",
            "evidence_representation": "image",
            "response_format": "boolean_json",
            "level": "complex",
            "choice_map": None,
            "question": "Can A reach B?",
            "image": "images/a.png",
        },
        {
            "request_id": "r-conflict",
            "task_id": "t-conflict",
            "request_sha256": "sha-conflict",
            "evidence_representation": "typed_graph_json",
            "response_format": "randomized_multiple_choice",
            "level": "complex",
            "choice_map": {"A": "YES", "B": "NO"},
            "question": "Can A reach B?",
            "image": None,
        },
    ]
    raw = [
        {
            "request_id": "r-budget",
            "request_sha256": "sha-budget",
            "status": "invalid_response",
            "raw_response": '{"answer":',
            "generation_limit_reached": True,
        },
        {
            "request_id": "r-conflict",
            "request_sha256": "sha-conflict",
            "status": "invalid_response",
            "raw_response": "A. NO",
        },
    ]
    key = {
        "request_answer_mappings": [
            {"request_id": "r-budget", "answer": True},
            {"request_id": "r-conflict", "answer": True},
        ],
        "answers": [
            {"task_id": "t-budget", "answer": True},
            {"task_id": "t-conflict", "answer": True},
        ],
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, requests)
    _write_jsonl(raw_path, raw)
    key_path.write_text(json.dumps(key))

    scored, summary = score_run(requests_path, raw_path, key_path)

    assert [row["response_classification"] for row in scored] == [
        "missing_final_answer",
        "conflicting_response",
    ]
    assert scored[0]["termination_classification"] == "confirmed_generation_budget_exhaustion"
    assert summary["overall"]["semantic_correct"] == 0


def test_conflicting_yes_no_prose_is_not_semantically_credited() -> None:
    assert (
        _response_classification(
            {"status": "invalid_response", "raw_response": "YES, although the answer is NO"},
            response_format="plain_yes_no",
            choice_map=None,
            strict_answer=None,
            semantic_answer=None,
            reference_answer=True,
        )
        == "conflicting_response"
    )


def test_parser_error_preserves_and_rescores_raw_model_output(tmp_path: Path) -> None:
    request = {
        "request_id": "r1",
        "task_id": "t1",
        "request_sha256": "sha1",
        "evidence_representation": "image",
        "response_format": "plain_yes_no",
        "level": "route",
        "choice_map": None,
        "question": "Can A reach B?",
        "image": "images/t1.png",
    }
    raw = {
        "request_id": "r1",
        "request_sha256": "sha1",
        "status": "response_parse_error",
        "raw_response": "YES",
        "error": "KeyError: choice_map",
    }
    key = {
        "request_answer_mappings": [{"request_id": "r1", "answer": True}],
        "answers": [{"task_id": "t1", "answer": True}],
    }
    requests_path = tmp_path / "requests.jsonl"
    raw_path = tmp_path / "raw.jsonl"
    key_path = tmp_path / "owner.json"
    _write_jsonl(requests_path, [request])
    _write_jsonl(raw_path, [raw])
    key_path.write_text(json.dumps(key))

    scored, summary = score_run(requests_path, raw_path, key_path)

    assert scored[0]["strict_answer"] is True
    assert scored[0]["semantic_correct_local_score_only"] is True
    assert scored[0]["response_classification"] == "strict_valid_correct"
    assert summary["by_representation"]["image"]["adapter_parse_errors"] == 1
    assert summary["by_representation"]["image"]["runtime_errors"] == 0

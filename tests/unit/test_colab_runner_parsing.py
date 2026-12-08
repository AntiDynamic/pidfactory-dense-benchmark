import json

import pytest
from scripts.run_response_collapse_colab import (
    _completed_request_ids,
    _semantic_answer,
    _strict_answer,
)


def test_boolean_json_strict_contract_rejects_markdown_fence() -> None:
    response = '```json\n{"answer": true}\n```'

    assert _strict_answer(response, "boolean_json", None) is None
    assert _semantic_answer(response, "boolean_json", None) is True


def test_boolean_json_strict_contract_accepts_only_boolean_value() -> None:
    assert _strict_answer('{"answer": false}', "boolean_json", None) is False
    assert _strict_answer('{"answer": false, "note": "extra"}', "boolean_json", None) is None
    assert _strict_answer('{"answer": "false"}', "boolean_json", None) is None
    assert _strict_answer('{"answer": true} trailing', "boolean_json", None) is None


def test_plain_yes_no_contract_is_exact() -> None:
    assert _strict_answer("YES", "plain_yes_no", None) is True
    assert _strict_answer("NO", "plain_yes_no", None) is False
    assert _strict_answer("The answer is YES", "plain_yes_no", None) is None


def test_randomized_multiple_choice_contract_uses_request_mapping() -> None:
    choices = {"A": "NO", "B": "YES"}

    assert _strict_answer("B", "randomized_multiple_choice", choices) is True
    assert _strict_answer("A", "randomized_multiple_choice", choices) is False
    assert _strict_answer("YES", "randomized_multiple_choice", choices) is None


def test_multiple_choice_semantics_recovers_only_matching_label_and_option() -> None:
    choices = {"A": "YES", "B": "NO"}

    assert _strict_answer("A. YES", "randomized_multiple_choice", choices) is None
    assert _semantic_answer("A. YES", "randomized_multiple_choice", choices) is True
    assert _semantic_answer("B: NO", "randomized_multiple_choice", choices) is False
    assert _semantic_answer("A. NO", "randomized_multiple_choice", choices) is None
    assert _semantic_answer("The answer is A. YES", "randomized_multiple_choice", choices) is None


def test_resume_requires_the_stored_request_fingerprint(tmp_path) -> None:
    output = tmp_path / "predictions.jsonl"
    rows = [{"request_id": "r1", "request_sha256": "expected"}]
    output.write_text(json.dumps({"request_id": "r1", "request_sha256": "expected"}) + "\n")
    assert _completed_request_ids(output, rows) == {"r1"}

    output.write_text(json.dumps({"request_id": "r1", "request_sha256": "stale"}) + "\n")
    with pytest.raises(ValueError, match="changed requests"):
        _completed_request_ids(output, rows)

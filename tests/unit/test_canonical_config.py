"""Unit tests for canonical hashing, typed config, and structured errors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pidfactory.canonical import canonical_hash, sha256_hex
from pidfactory.config import GeneratorConfig, load_config
from pidfactory.errors import PidfactoryError


def test_canonical_hash_ignores_mapping_key_order() -> None:
    first = canonical_hash({"b": 2, "a": [1, 3, {"d": 4, "c": 5}]})
    second = canonical_hash({"a": [1, 3, {"c": 5, "d": 4}], "b": 2})
    assert first == second
    assert len(first) == 64


def test_sha256_hex_is_stable_for_utf8_payload() -> None:
    first = sha256_hex(b"pidfactory")
    second = sha256_hex(b"pidfactory")
    assert first == second
    assert len(first) == 64
    assert first != sha256_hex(b"pidfactory!")


def test_load_config_accepts_json_yaml_toml_and_overrides(tmp_path: Path) -> None:
    for name, text in (
        ("config.json", '{"seed": 7, "count": 3, "max_attempts": 9}'),
        ("config.yaml", "seed: 7\ncount: 3\nmax_attempts: 9\n"),
        ("config.toml", "seed = 7\ncount = 3\nmax_attempts = 9\n"),
    ):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        cfg = load_config(path, count=5, output_dir=str(tmp_path))
        assert cfg.seed == 7
        assert cfg.count == 5
        assert cfg.max_attempts == 9
        assert cfg.output_dir == str(tmp_path)


def test_load_config_rejects_unknown_keys_and_bad_attempt_budget(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("seed: 1\nunknown_key: true\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)
    with pytest.raises(ValueError, match="max_attempts"):
        GeneratorConfig(seed=1, count=5, max_attempts=4)


def test_layout_pair_setting_preserves_older_default_snapshots() -> None:
    default_config = GeneratorConfig()
    assert "generate_layout_pairs" not in default_config.snapshot()

    disabled = GeneratorConfig(generate_layout_pairs=False)
    assert disabled.snapshot()["generate_layout_pairs"] is False


def test_layout_invariance_cannot_disable_layout_pairs() -> None:
    with pytest.raises(ValueError, match="layout_invariance requires generate_layout_pairs=true"):
        GeneratorConfig(
            grammar_profile="diagnostic_v3",
            target_capabilities=("layout_invariance",),
            generate_layout_pairs=False,
        )


def test_diagnostic_config_rejects_capability_without_an_oracle_operation() -> None:
    with pytest.raises(ValueError, match="no executable question operation"):
        GeneratorConfig(
            grammar_profile="diagnostic_v3",
            target_capabilities=("distractor_resistance",),
        )


def test_load_config_rejects_unsafe_yaml_tag(tmp_path: Path) -> None:
    path = tmp_path / "unsafe.yaml"
    path.write_text('seed: !!python/object/apply:os.system ["echo unsafe"]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid yaml"):
        load_config(path)


def test_pidfactory_error_is_json_safe_and_carries_exit_code() -> None:
    error = PidfactoryError("test_code", "message", {"nested": {"ok": True}}, exit_code=7)
    payload = json.loads(json.dumps(error.to_dict()))
    assert payload["error"]["code"] == "test_code"
    assert payload["error"]["details"]["nested"]["ok"] is True
    assert error.exit_code == 7

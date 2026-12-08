"""Canonical serialization and stable hashes.

Canonical content never contains timestamps, absolute paths, random object IDs, or
representation details of the host machine. It is safe to use for replay checks.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize a JSON-compatible value deterministically."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(payload: bytes) -> str:
    """Return the SHA-256 hex digest of *payload*."""
    return hashlib.sha256(payload).hexdigest()


def canonical_hash(value: Any) -> str:
    """Hash a JSON-compatible value using canonical serialization."""
    return sha256_hex(canonical_json_bytes(value))

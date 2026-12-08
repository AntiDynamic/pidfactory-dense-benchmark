# Testing strategy

[Documentation](README.md)

Choose checks that exercise the changed contract. The full suite is intended for release checkpoints and high-risk changes rather than every edit.

| Tier | Command |
| --- | --- |
| Fast | `uv run pytest -q -m "not integration and not slow and not research"` |
| Integration | `uv run pytest -q -m integration` |
| Slow saved-run verification | `uv run pytest -q -m slow` |
| Full release | `uv run pytest -q --durations=30` |
| Static analysis | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` |

Research experiments run explicitly using their own scripts and artifacts. Unit and property tests exercise typed semantics, deterministic behavior and invariants; negative fixtures mutate real graph or visual artifacts. Integration tests exercise the CLI and persisted runs.

The session fixture cache generates a run once per configuration and copies it into independent temporary directories. Tests mutating records must not share mutable task data or filesystem paths.

For release verification see the [release matrix](handoff/TEST_RELEASE.md). Historical results are retained in [validation evidence](VALIDATION_EVIDENCE.md); they are tied to recorded source revisions and environments.

# Contributing

[Documentation](docs/README.md)

PIDFactory uses Python 3.13 and uv. Keep changes focused on the agreed behavior and preserve the graph, artifact and evaluation contracts described in the product manual.

```sh
uv sync --locked --dev
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not integration and not slow and not research"
```

Develop on a dedicated branch. Review affected source and tests; include focused regression coverage and the commands actually executed in the pull request. Obtain maintainer approval before merging or changing shared platform behavior. Documentation-only changes require link, command and claim verification rather than model inference.

For generator changes, preserve deterministic seeds, finite attempt budgets and named rejection reasons. For rendering changes, inspect native PNGs and include negative geometry cases. For evaluation changes, preserve the answer-free boundary, frozen inputs and separate response states.

Keep generated runs, keys, model weights and private mappings outside tracked source. Never overwrite frozen experiment artifacts; create a separately versioned run. See [security](docs/SECURITY.md), [testing](docs/TESTING_STRATEGY.md), [platforms](docs/handoff/PLATFORMS.md) and [evidence handling](docs/handoff/EVIDENCE.md).

Package metadata declares a proprietary license. Obtain permission before publication or redistribution; see [dependency notices](docs/LIBRARY_NOTICES.md).

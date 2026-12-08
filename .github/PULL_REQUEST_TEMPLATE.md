## Linked issue and purpose

Closes #<!-- replace with a real issue number, or remove if not closing one -->

Why is this needed and what behavior changes?

## Scope and implementation

- Summary of small, focused changes:
- Explicit non-goals / intentionally unchanged behavior:
- Alternatives considered (if relevant):

## Verification (only list commands actually run)

- [ ] `uv run ruff format --check .`
- [ ] `uv run ruff check .`
- [ ] `uv run mypy src`
- [ ] Relevant focused tests (list exact selectors below)
- [ ] `uv run pytest -q -m "not integration and not slow and not research"` when relevant
- [ ] Full pytest/release verification only if this is a release or explicitly approved high-risk change
- [ ] `uv build`
- [ ] Additional integration/security/performance checks if relevant:

Docs-only changes: record diff/link/command checks; mark unrelated test gates N/A. Platform changes: list new files, OS/hardware verified, existing Windows workflow preserved, shared changes and compatibility evidence. Research changes: link freeze/hash, original failures/retries, and evidence. See [handoff](../docs/handoff/README.md).

**Actual results:** [commands, counts, failures and skips — no guessing]

## Risks, security and operations

- [ ] No secrets/private data, accidental generated files, or unrelated changes
- [ ] Dependency and permission changes explained
- [ ] Compatibility and migration impact documented where relevant
- [ ] Rollback/recovery steps if production/data changes
- [ ] CI green at latest SHA and independent review requested where required

## Evidence and review notes

Reproduction screenshots/log excerpts (redacted), test cases, caveats, and reviewer focus areas.

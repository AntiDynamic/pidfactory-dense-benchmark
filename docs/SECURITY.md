# Security and data handling

[Documentation](README.md)

PIDFactory separates owner-side artifacts from model-facing requests. Treat model responses, configuration files, archives and external content as untrusted inputs.

## Data boundaries

- Keep API credentials, model weights, private owner mappings and generated local runs outside tracked source. Never put secrets in logs, screenshots, prompts or URLs.
- Studio provider keys entered through the protected panel are transient server-memory values; they are never included in status responses or persisted to disk, and process restarts clear them. Durable provider credentials belong in the deployment secret store.
- Send only the permitted image/question payload to real models. The answer key, semantic graph and diagnostic overlays are owner-side evidence; structured graph diagnostics are separate, declared conditions.
- Use validated schemas, safe parsers, constrained paths, bounded attempts and timeouts. Reject path traversal and malformed artifacts. Avoid untrusted shell interpolation and unsafe archive extraction.
- Verify third-party model and dependency provenance, revisions, licenses and hashes before use. Preserve the lockfile and review dependency changes.

## Repository and execution

The offline pipeline does not require network or spend permissions. External inference, data transfer and privileged operations require explicit authorization. Use least-privilege credentials, isolated environments, verified HTTPS for network integrations, and bounded retry policies. Do not log sensitive response bodies.

CI should use SHA-pinned external actions and minimal token permissions. Do not run untrusted PR code with privileged secrets or interpolate PR text into shell commands. Require passing checks and authorized merges; review workflow and security changes separately. Repository protection settings must be verified before claiming enforcement.

If a credential is exposed, stop distribution, notify the maintainer and rotate or revoke it. Removing a file does not erase Git history.

See [validation](../VALIDATION.md), [evaluation](../EVALUATION.md), [evidence handling](handoff/EVIDENCE.md) and [contribution guidance](../CONTRIBUTING.md).

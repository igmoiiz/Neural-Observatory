# ADR 0006 — Python workspace managed with uv

- **Status:** Accepted 2026-12-07
- **Date:** 2026-12-07

## Context

The repository will contain several Python packages: `no-ir`,
`event-schema`, the API, the analysis worker and the runtime agent. These
need one reproducible environment for development and CI. The development
machine has several interpreters installed (3.11, 3.12 and 3.14), and bare
`python` resolves to 3.14, not the 3.12 baseline.

## Options considered

1. **pip with `requirements.txt` per package.** No workspace support, and
   no lockfile across packages.
2. **Poetry.** Workspace support is limited.
3. **uv workspace.** One lockfile, fast installs, and interpreter pinning
   through `.python-version`.

## Decision

Use a uv workspace rooted at `pyproject.toml`, with members under
`packages/*` (and `services/*` later).

- Pin Python 3.12 in `.python-version`.
- Commit `uv.lock`.
- Run all commands through `uv run`.
- Unit tests live in `packages/<name>/tests`. Root `tests/` holds
  cross-package tests.

## Consequences

- Contributors need uv installed.
- CI uses `uv sync --locked`.
- The runtime agent is **not** a workspace dependency of target projects.
  It is installed into the target environment separately (ADR 0005).

## Revisit when

- uv blocks a needed workflow, or the runtime agent needs a separate
  distribution channel.

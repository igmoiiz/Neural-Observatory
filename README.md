# Neural Observatory

A local-first platform that connects to AI/ML repositories, discovers
models and pipelines, reconstructs evidence-backed architectures, and
visualizes model structure and observed execution.

**Status:** Phase 0 complete: technical design plus the NO-IR schema package
(`packages/no-ir`). Nothing user-facing is implemented yet.

## Development

Requires [uv](https://docs.astral.sh/uv/). Python 3.12 is pinned in
`.python-version`.

```
uv sync
uv run pytest
uv run ruff check .
```

## Documents

- [Architecture.md](Architecture.md) — system design and the NO-IR
  representation.
- [Rules.md](Rules.md) — engineering rules, tests and fixtures.
- [Security.md](Security.md) — threat model and execution policy.
- [CLAUDE.md](CLAUDE.md) — agent instructions and the canonical roadmap.
- [docs/architecture/phase-0-design.md](docs/architecture/phase-0-design.md) — Phase 0
  technical design.
- [docs/architecture/adr/](docs/architecture/adr/README.md) — Architecture
  Decision Records.

## License

Proprietary. All rights reserved. See [LICENSE.md](LICENSE.md).

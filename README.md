# Neural Observatory

A local-first platform that connects to AI/ML repositories, discovers
models and pipelines, reconstructs evidence-backed architectures, and
visualizes model structure and observed execution.

**Status:** W6 complete: transformer explorer. Done so far:

- the NO-IR schema (`packages/no-ir`);
- runtime events (`packages/event-schema`);
- an API skeleton (`services/api`);
- a safe repository scanner and PyTorch static discovery;
- approved, isolated runs through a runtime agent (trusted code only);
- structural inspection and tracing of PyTorch models into NO-IR graphs;
- live training telemetry from a project's own training script;
- generation tracing: KV cache, next-token probabilities and attention maps;
- a web UI (`apps/web`) to scan, approve, run and explore graphs down to source, with TypeScript types
  generated from NO-IR (`packages/frontend-types`).

To use it, start the API and the web UI in two terminals, both in this folder,
then open http://127.0.0.1:3000:

```
uv run neural-observatory-api
npm run web:dev
```

Inspecting a model runs its code, so it needs a Python environment with that
project's PyTorch. Use one inside the project (`.venv`) or keep it separate in
`~/.neural-observatory/envs/<name>`.

## Development

Requires [uv](https://docs.astral.sh/uv/). Python 3.12 is pinned in
`.python-version`.

```
uv sync
uv run pytest
uv run --group torch pytest     # also runs the PyTorch inspection tests (CPU-only torch)
uv run ruff check .
uv run neural-observatory-api   # http://127.0.0.1:8765/api/v1/health
```

Web UI (Node.js 22+; see [apps/web/README.md](apps/web/README.md)):

```
npm ci
npm run web:dev                 # http://127.0.0.1:3000, proxies /api/v1 to :8765
npm run web:test
npm run web:e2e                 # real API with schema-test graphs + Playwright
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

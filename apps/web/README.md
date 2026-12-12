# apps/web — Neural Observatory web UI

Add a local folder, scan it, approve and run a model inspection, then explore the
captured NO-IR graph down to its source code.

- Next.js 16 (App Router), TypeScript `strict`, Tailwind CSS 4.
- TanStack Query for API data; React Flow (`@xyflow/react` 13) for the
  canvas; ELK (`elkjs`, layered, hierarchical) for auto-layout.
- Types come from `@neural-observatory/frontend-types`, generated from the
  NO-IR JSON Schema (ADR 0004). Do not hand-edit them.

## Running

From the repository root:

```
npm ci
uv run neural-observatory-api      # API on 127.0.0.1:8765 (separate terminal)
npm run web:dev                    # UI on 127.0.0.1:3000
```

The browser only talks to the Next.js origin. `next.config.ts` rewrites
`/api/v1/*` to `NEURAL_OBSERVATORY_API_ORIGIN` (default
`http://127.0.0.1:8765`), so the API needs no CORS. The origin must be a
loopback `http` URL. Rewrites are resolved at **build time**: rebuild after
changing it.

## Tests

| Command | What it runs |
|---|---|
| `npm run web:lint` | ESLint (`eslint-config-next` core-web-vitals + TypeScript) |
| `npm run typecheck -w @neural-observatory/web` | `next typegen` + `tsc --noEmit` |
| `npm run web:test` | Vitest + Testing Library component and unit tests (jsdom) |
| `npm run web:e2e` | Playwright smoke test (Chromium) |
| `npm run types:check` | Generated types match the committed NO-IR schema |

`web:e2e` starts two servers itself:

1. `uv run python apps/web/e2e/fixture_api.py serve` — the real
   `services/api` app on port **8799** with a fresh temporary SQLite
   database. It creates two projects and stores the graphs in
   `test/fixtures/*.json` through `observatory_api.graph_store.save_graph`,
   which re-validates them with Pydantic.
2. A production build of this app in `.next-e2e/`, rewritten to port 8799,
   served on port **3100**.

The ports differ from the defaults so a running developer instance is never
reused or written to. Install the browser once with
`npx playwright install chromium` (in `apps/web`).

The fixture graphs are **schema test data**: hand-built, with provenance
`adapter: schema-test-data` and a `detail` saying so. They are not golden
graphs and were not captured from any model. The partial graph deliberately
uses every evidence kind (`structural`, `static`, `traced`, `runtime`,
`inferred`, `user_defined`) so the badges and inspector are exercised; its
`static` source reference (`tiny_lm/model.py`) points at a file that does
not exist. Regenerate them with
`uv run python apps/web/e2e/fixture_api.py write`; CI fails if they drift
from the builder (`... check`).

## Evidence and honesty rules in the UI

- Every node shows an evidence badge per provenance kind. Each badge has a
  glyph, a short text label and a colour; colour is never the only cue.
- The "Incomplete capture" banner shows unless the producer asserted
  `is_complete: true`. Graph-level limitations are listed in it; node and
  edge limitations are marked ⚠ on the element and listed in the inspector.
- Unknown values are shown as unknown, never filled in: `rank unknown` for a
  `null` shape, `?` (with an "unknown dimension" tooltip) for a `null`
  dimension, and "not recorded" for missing dtypes, counts and sources.
- Only schema defaults are applied to missing fields
  (`src/lib/graph.ts`); nothing else is inferred.
- Edge types differ by dash pattern and text label, not only colour.

## Keyboard

- `Tab` reaches the node list, the canvas nodes and edges, the zoom
  controls and the inspector. `Enter` or `Space` on a canvas node or edge
  selects it; the node list buttons select on `Enter`.
- The node list mirrors the hierarchy and is the screen-reader-friendly way
  to browse the graph.

## Known limitations

- The whole graph is loaded at once. Blocks collapse, but "Expand all" on a very
  large graph will be slow.
- The inspection form takes one example input. Models with several inputs need the
  API.
- Runs are not listed, so leaving the page during a run loses its progress view.
  A captured graph still appears on the project page.
- `subgraph_ref` is shown in the inspector but not followed.
- Layout runs on the main thread (`elk.bundled.js`). If ELK fails, a plain
  column layout is used and a notice says so.
- API envelope types are hand-written (`src/lib/api-types.ts`); only NO-IR
  types are generated so far.
- No search, filtering or SVG/PNG export yet.
- The layout targets desktop widths; narrow screens are not designed for.
- `packages/frontend-types/scripts/generate.mjs` pins NO-IR schema version
  `0.1.0`; a new schema file version must be wired in by hand (the drift
  check does not notice a new file).
- `elkjs` is EPL-2.0 licensed (used unmodified as a dependency).

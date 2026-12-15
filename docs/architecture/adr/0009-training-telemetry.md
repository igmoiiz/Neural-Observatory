# ADR 0009 — Training telemetry from hooks, delivered by polling

- **Status:** Proposed
- **Date:** 2026-12-15

## Context

W5 has to show what happens while a project's own training script runs: loss,
learning rate, gradients and activations. Training scripts differ in every
project. CLAUDE.md names WebSockets for live telemetry. The web UI reaches the
API only through a same-origin Next.js rewrite, which keeps the API free of CORS.

## Options considered

- **Getting data:**
  - ask projects to call an SDK;
  - parse their logs;
  - install hooks around their unchanged script.
- **Delivery:**
  - WebSocket from the API;
  - polling the existing replay endpoint (`GET /runs/{id}/events?after=`).

## Decision

1. **Hooks, no code changes.** The agent runs the approved script as `__main__`
   with global optimizer-step hooks, global module forward hooks and a wrapper
   around `Tensor.backward`. Metrics are named for what was observed: for
   example `backward_value` rather than "loss", and `grad_norm_at_step`,
   measured after any clipping.
2. **Bounded at the source.** Metric updates are sampled to at most 4 per
   second and marked `sampled`. Activation snapshots are taken at most once a
   second. The supervisor also rate-limits and drops floods, counting them,
   instead of failing the run. Non-finite values travel as `"nan"`, `"inf"` or
   `"-inf"` (event schema 0.2.0).
3. **A step limit is the normal way to bound a run.** It stops the script
   cleanly between steps. Stop and the time limit kill it, which the disclosure
   states.
4. **Polling for v1.** The UI polls the replay endpoint every 0.7 s. It uses
   the same origin, Host and Origin protections as every other request, and
   needs no upgrade support in the rewrite and no WebSocket Origin check.
5. **Overlays only on an identical model.** Activations are drawn on a graph
   only when the running model's module paths, types and own parameter shapes
   equal the graph's.

## Consequences

- Any PyTorch training script can be observed without editing it. A script
  that never calls `optimizer.step()` reports activations but no steps.
- Hook overhead is measured and shown per run.
- Polling adds up to 0.7 s of latency and one request per stream.

## Revisit when

- Latency matters (for example token-by-token generation in W6), or a remote
  UI is supported. Then add a WebSocket endpoint with an Origin check on the
  handshake.

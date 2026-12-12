# ADR 0008 — Inspection recipes, meta-device capture and server-side normalization

- **Status:** Proposed
- **Date:** 2026-12-12

## Context

Structural inspection has to import project code, build a model with the
right arguments and trace it, inside an approved run (ADR 0001, ADR 0005).
Models need constructor arguments, often from a config file. Real models can
be too large to allocate, call methods that bypass `Module.__call__`, and
branch on input shapes.

## Options considered

- **Constructor arguments:** guess them from the signature; let the user
  supply Python code; or use a declarative recipe.
- **Device:** allocate real weights, or build on PyTorch's `meta` device.
- **Tracing:** symbolic FX only, `torch.export` only, or export with FX as a
  fallback.
- **Where NO-IR is built:** in the target interpreter, or on the server.

## Decision

1. **Declarative recipe.** The client names a class found by the latest scan
   and gives JSON arguments. `$construct` builds another discovered class and
   `$config` reads one key of a project config file. The server resolves all
   of it to literal values, which become part of the hashed approval.
   Arguments are never guessed. The argument digest is part of the model ID,
   because a graph describes one configured instance.
2. **`meta` device by default.** No weights are allocated and no values are
   computed. `cpu` is available for models whose constructor or forward pass
   needs real values. Shapes seen on `meta` are labelled `traced`; on `cpu`
   they are labelled `runtime`.
3. **`torch.export`, then FX.** Each failure is recorded as a limitation and
   the module tree is kept. Data-flow edges come only from a trace.
4. **Direct method calls are routed through `__call__`** during capture, for
   project modules that the plain forward pass did not enter. The same method
   body runs with the same arguments, and the trace then credits the right
   module.
5. **Raw facts cross the boundary, not NO-IR.** The capture script writes a
   bounded JSON file into the run folder. The server treats it as untrusted,
   validates it, assigns IDs and builds the graph.
6. **Torch is a development dependency group only**, pinned to the CPU index.
   No package depends on it.

## Consequences

- Large models can be inspected without memory for their weights.
- One built-in leaf layer is one node. Other operations are separate nodes.
- A graph shows one path, in eval mode, for one set of input shapes, so
  `is_complete` is always false for now.
- `torch` reports only stack frames of functions named `forward`, so an
  operation's source line is the nearest enclosing `forward()`.
- Op node IDs use trace names, which are renumbered when the model changes.
  They are marked `id_stable: false`.

## Revisit when

- Dynamic shapes are needed, or a model needs arguments that JSON cannot
  express.
- W5 needs real execution with values.

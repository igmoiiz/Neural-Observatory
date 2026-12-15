# ADR 0010 — Observe the project's own generation loop

- **Status:** Proposed
- **Date:** 2026-12-15

## Context

The transformer explorer must show attention, the KV cache and token
generation as they really happen. Projects implement these differently:
- their own cache classes;
- Hugging Face `Cache` objects;
- manual attention or `scaled_dot_product_attention`;
- their own sampling.

A generic generation loop written by Neural Observatory would show its own
behaviour, not the project's.

## Options considered

1. Write a generic decoding loop and call the model.
2. Require a project adapter for each cache and sampling style.
3. Run the project's own generation script under hooks and record what the
   model is called with and what it returns.

## Decision

Option 3: a `generation_trace` task that runs a discovered script.

- **Per model call:** input shape and last input ids; every tensor returned
  besides the logits, with its path, shape, dtype and bytes (the cache, if any);
  and the top-k of a plain softmax over the last-position logits. That is the
  model's distribution before the project's sampling, and it is labelled so.
- **Attention:** probabilities are recorded by intercepting softmax over the
  last dimension of 4-D tensors inside the model.
  `scaled_dot_product_attention`, whose probabilities never exist in memory,
  is recomputed once from its own inputs. Maps over 256 positions are skipped
  and counted, never resampled.
- **Storage:** maps go to a size-limited artifact file, validated by the server
  and stored compressed (`run_artifacts`), because they would not fit in events.
- **Token labels** come only from a project vocabulary file named in the
  approval. Otherwise ids are shown.
- **Bounded:** a call limit stops the script cleanly.

## Consequences

- Works with any PyTorch decoding loop, including the project's KV cache and
  sampler. Nothing is reimplemented.
- Attention computed without softmax (for example a fused custom kernel) is
  not captured. The run then reports zero maps rather than estimating them.
- Q, K and V vectors themselves are not recorded, only their effect: scores
  and probabilities. The cache tensors show K and V shapes and sizes.

## Revisit when

- A fused attention kernel needs support.
- Per-head Q/K/V vectors are needed for a specific analysis.

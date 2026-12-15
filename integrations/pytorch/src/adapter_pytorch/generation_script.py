"""PyTorch generation tracing. Runs ONLY inside an approved generation run.

Loaded by file path by the runtime agent before the project's own script starts
(Python 3.9+, standard library and the target's torch). The project's own code
decides the prompt, the cache and the sampling; this only observes it.

Recorded per call of the root model (the first module called from outside any
other module):

- input shape and the last input token ids;
- tensors returned besides the first (for example a KV cache): their position in
  the returned structure, shape, dtype and size in bytes;
- the model's top-k next-token probabilities at the last position, i.e. a plain
  softmax over the returned logits, before any temperature, top-k/top-p or other
  sampling the project applies afterwards.

Attention probabilities are captured for the first ``attention_calls`` calls by
intercepting softmax over the last dimension of 4-D tensors (and
``scaled_dot_product_attention``, whose probabilities are recomputed from its own
inputs) inside the model. Each map is batch item 0, credited to the innermost
module that was running. Maps over ``MAX_MAP_SIDE`` positions are skipped and
counted, never resampled.
"""

from __future__ import annotations

import json
import math
import time

MAX_MAP_SIDE = 256
MAX_MAP_FLOATS = 4_000_000
MAX_LAST_IDS = 16
MAX_CACHE_ENTRIES = 256


def _prob(x):
    """Rounded probability; NaN (a fully masked row) becomes null."""
    return round(x, 5) if math.isfinite(x) else None


class StopGeneration(BaseException):
    """Raised after the approved number of model calls; a BaseException so that
    ``except Exception`` in project code does not swallow it."""


def _walk(value, path, out):
    import torch

    if len(out) >= MAX_CACHE_ENTRIES:
        return
    if isinstance(value, torch.Tensor):
        out.append((path, value))
    elif isinstance(value, dict):
        for k, v in value.items():
            _walk(v, f"{path}.{k}", out)
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _walk(v, f"{path}[{i}]", out)
    elif hasattr(value, "to_legacy_cache"):  # Hugging Face Cache objects
        _walk(value.to_legacy_cache(), f"{path}.cache", out)


class Tracer:
    def __init__(self, send, recipe, artifact_path):
        self.send = send
        self.max_calls = recipe.get("max_model_calls")
        self.attention_calls = int(recipe.get("attention_calls") or 0)
        self.top_k = int(recipe.get("top_k") or 10)
        self.artifact_path = artifact_path
        self.root = None
        self.names = {}
        self.stack = []
        self.calls = 0
        self.maps = []
        self.map_floats = 0
        self.skipped_maps = 0
        self.hook_seconds = 0.0
        self.started = time.perf_counter()
        self.stopped_at_limit = False
        self.suppress = False
        """Set while recomputing SDPA probabilities, so that softmax is not recorded twice."""
        self.handles = []
        self.restore = []

    # --------------------------------------------------------------- installs

    def install(self):
        import torch
        import torch.nn.functional as F
        from torch.nn.modules import module as module_hooks

        tracer = self
        originals = {
            "torch.softmax": (torch, "softmax", torch.softmax),
            "F.softmax": (F, "softmax", F.softmax),
            "Tensor.softmax": (torch.Tensor, "softmax", torch.Tensor.softmax),
        }

        def wrap(original):
            def softmax(input, *args, **kwargs):
                result = original(input, *args, **kwargs)
                dim = kwargs.get("dim", args[0] if args else None)
                if (
                    dim in (-1, 3)
                    and isinstance(input, torch.Tensor)
                    and input.dim() == 4
                    and tracer.recording()
                ):
                    tracer.record_map("softmax", result)
                return result

            return softmax

        for owner, name, original in originals.values():
            setattr(owner, name, wrap(original))
            self.restore.append((owner, name, original))

        sdpa = getattr(F, "scaled_dot_product_attention", None)
        if sdpa is not None:

            def attention(
                query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, scale=None, **kw
            ):
                out = sdpa(
                    query,
                    key,
                    value,
                    attn_mask=attn_mask,
                    dropout_p=dropout_p,
                    is_causal=is_causal,
                    scale=scale,
                    **kw,
                )
                if tracer.recording() and query.dim() == 4 and not kw.get("enable_gqa"):
                    start = time.perf_counter()
                    tracer.suppress = True
                    try:
                        with torch.no_grad():
                            s = scale if scale is not None else 1.0 / math.sqrt(query.size(-1))
                            scores = (query[:1] @ key[:1].transpose(-2, -1)).float() * s
                            if is_causal:
                                t, n = scores.shape[-2:]
                                mask = torch.ones(
                                    t, n, dtype=torch.bool, device=scores.device
                                ).tril(n - t)
                                scores = scores.masked_fill(~mask, float("-inf"))
                            if attn_mask is not None:
                                m = attn_mask[:1] if attn_mask.dim() == 4 else attn_mask
                                scores = (
                                    scores.masked_fill(~m, float("-inf"))
                                    if m.dtype == torch.bool
                                    else scores + m
                                )
                            probs = scores.softmax(-1)
                    finally:
                        tracer.suppress = False
                    tracer.record_map("scaled_dot_product_attention", probs)
                    tracer.hook_seconds += time.perf_counter() - start
                return out

            F.scaled_dot_product_attention = attention
            self.restore.append((F, "scaled_dot_product_attention", sdpa))
        self.handles += [
            module_hooks.register_module_forward_pre_hook(self._enter),
            module_hooks.register_module_forward_hook(self._leave),
        ]

    def uninstall(self):
        for handle in self.handles:
            handle.remove()
        for owner, name, original in reversed(self.restore):
            setattr(owner, name, original)

    # ---------------------------------------------------------------- modules

    def recording(self):
        return (
            not self.suppress
            and self.root is not None
            and bool(self.stack)
            and self.calls < self.attention_calls
        )

    def _enter(self, module, args):
        start = time.perf_counter()
        if not self.stack and self.root is None:
            self.root = module
            self.names = {id(m): path for path, m in module.named_modules()}
        self.stack.append(module)
        if module is self.root and len(self.stack) == 1:
            self.current_input = args[0] if args else None
        self.hook_seconds += time.perf_counter() - start

    def _leave(self, module, _args, output):
        self.stack.pop()
        if module is not self.root or self.stack:
            return
        start = time.perf_counter()
        self._record_call(output)
        self.calls += 1
        self.hook_seconds += time.perf_counter() - start
        if self.max_calls is not None and self.calls >= self.max_calls:
            self.stopped_at_limit = True
            raise StopGeneration()

    # ----------------------------------------------------------------- record

    def record_map(self, source, probs):
        start = time.perf_counter()
        module = next((m for m in reversed(self.stack) if id(m) in self.names), None)
        q, k = int(probs.shape[-2]), int(probs.shape[-1])
        floats = int(probs.shape[1]) * q * k
        if q > MAX_MAP_SIDE or k > MAX_MAP_SIDE or self.map_floats + floats > MAX_MAP_FLOATS:
            self.skipped_maps += 1
        else:
            data = probs[0].detach().float().cpu()
            self.maps.append(
                {
                    "call": self.calls + 1,
                    "module_path": self.names.get(id(module), "") if module is not None else "",
                    "source": source,
                    "heads": int(probs.shape[1]),
                    "query_length": q,
                    "key_length": k,
                    "probabilities": [
                        [[_prob(x) for x in row] for row in head] for head in data.tolist()
                    ],
                }
            )
            self.map_floats += floats
        self.hook_seconds += time.perf_counter() - start

    def _record_call(self, output):
        import torch

        found = []
        _walk(output, "output", found)
        logits = found[0][1] if found else None
        message = {"call": self.calls + 1, "cache_tensors": [], "top": []}
        ids = self.current_input
        if isinstance(ids, torch.Tensor):
            message["input_shape"] = [int(d) for d in ids.shape]
            if ids.dim() >= 1 and not ids.is_floating_point():
                message["last_input_ids"] = [
                    int(x) for x in ids.reshape(-1, ids.shape[-1])[0, -MAX_LAST_IDS:]
                ]
        for path, tensor in found[1:]:
            message["cache_tensors"].append(
                {
                    "path": path,
                    "shape": [int(d) for d in tensor.shape],
                    "dtype": str(tensor.dtype).replace("torch.", ""),
                    "bytes": int(tensor.numel() * tensor.element_size()),
                }
            )
        if logits is not None and logits.dim() >= 2 and logits.is_floating_point():
            last = logits.detach().reshape(-1, logits.shape[-2], logits.shape[-1])[0, -1].float()
            if torch.isfinite(last).all():
                probs = last.softmax(-1)
                values, indices = probs.topk(min(self.top_k, probs.numel()))
                message["top"] = [
                    {"token_id": int(i), "probability": float(v)}
                    for v, i in zip(values, indices)  # noqa: B905 (Python 3.9 targets)
                ]
                message["logits_shape"] = [int(d) for d in logits.shape]
            else:
                message["non_finite_logits"] = True
        self.send("generation_step", message)

    def write_artifact(self):
        with open(self.artifact_path, "w", encoding="utf-8") as fh:
            json.dump({"maps": self.maps, "skipped_maps": self.skipped_maps}, fh, allow_nan=False)

    def summary(self):
        return {
            "model_calls": self.calls,
            "attention_maps": len(self.maps),
            "skipped_maps": self.skipped_maps,
            "hook_seconds": round(self.hook_seconds, 4),
            "wall_seconds": round(time.perf_counter() - self.started, 4),
            "stopped_at_limit": self.stopped_at_limit,
        }


def run(recipe, send, script, artifact_path):
    """Install tracing, call ``script()`` (the project's own), then report."""
    tracer = Tracer(send, recipe, artifact_path)
    tracer.install()
    try:
        script()
    except StopGeneration:
        pass
    finally:
        tracer.uninstall()
        tracer.write_artifact()
        send("generation_summary", tracer.summary())

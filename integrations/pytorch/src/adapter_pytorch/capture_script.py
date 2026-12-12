"""PyTorch capture script. Runs ONLY inside an approved run, in the target interpreter.

Loaded by file path by the runtime agent, so it must stay a single file that
needs nothing but the standard library and the target's own torch (Python 3.9+).

It imports the approved model class, builds it from the approved recipe and
records raw facts. It never loads checkpoints, never records tensor values and
never interprets what it saw: categories, IDs and the NO-IR graph are produced
by the server from this file's output, which the server treats as untrusted.
"""

from __future__ import annotations

import importlib
import inspect
import json
import os
import re
import sys

CAPTURE_VERSION = "0.1.0"
MAX_MODULES = 20_000
MAX_OPS = 20_000
MAX_TEXT = 500
_FRAME = re.compile(r'File "(.+?)", line (\d+)')


class CaptureError(Exception):
    def __init__(self, code, exc):
        super().__init__(f"{type(exc).__name__}: {exc}"[:MAX_TEXT])
        self.code = code


def _short(exc):
    return f"{type(exc).__name__}: {exc}"[:MAX_TEXT]


def _relative(root, path):
    """Path relative to the project root with '/' separators, or None if outside it."""
    try:
        rel = os.path.relpath(os.path.realpath(path), root)
    except (OSError, ValueError):
        return None
    if rel.startswith("..") or os.path.isabs(rel):
        return None
    return rel.replace(os.sep, "/")


def _tensor_spec(value):
    import torch

    if isinstance(value, torch.Tensor):
        return {"shape": [int(d) for d in value.shape], "dtype": str(value.dtype)[6:]}
    return None


def _flatten_specs(value):
    spec = _tensor_spec(value)
    if spec is not None:
        return [spec]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        return [s for item in value for s in _flatten_specs(item)]
    return []


# ------------------------------------------------------------------ building


def _load_class(module, name):
    return getattr(importlib.import_module(module), name)


def _resolve(value):
    """Materialise recipe values; ``{"$construct": ...}`` builds an approved project class."""
    if isinstance(value, dict):
        if set(value) == {"$construct"}:
            spec = value["$construct"]
            kwargs = {k: _resolve(v) for k, v in spec["arguments"].items()}
            return _load_class(spec["module"], spec["class_name"])(**kwargs)
        return {k: _resolve(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v) for v in value]
    return value


def _build(recipe):
    import torch

    try:
        cls = _load_class(recipe["module"], recipe["class_name"])
    except BaseException as exc:
        raise CaptureError("import_failed", exc) from exc
    if not (isinstance(cls, type) and issubclass(cls, torch.nn.Module)):
        raise CaptureError("not_a_module", TypeError("target is not an nn.Module class"))
    try:
        kwargs = {k: _resolve(v) for k, v in recipe["arguments"].items()}
        torch.manual_seed(0)
        with torch.device(recipe["device"]):
            model = cls(**kwargs)
    except BaseException as exc:
        raise CaptureError("construction_failed", exc) from exc
    return model.eval()


# ------------------------------------------------------------------- modules


def _class_source(root, cls):
    try:
        path = inspect.getsourcefile(cls)
        lines, start = inspect.getsourcelines(cls)
    except (OSError, TypeError):
        return None
    rel = _relative(root, path) if path else None
    if rel is None:
        return None
    return {"path": rel, "line_start": start, "line_end": start + len(lines) - 1}


def _scalar_attributes(module):
    """Public scalar settings such as in_features; never tensors or arbitrary objects."""
    out = {}
    for key, value in vars(module).items():
        if key.startswith("_") or key == "training" or len(out) >= 40:
            continue
        items = value if isinstance(value, tuple) else (value,)
        if len(items) <= 8 and all(isinstance(v, (bool, int, float, str)) for v in items):
            if any(isinstance(v, str) and len(v) > 200 for v in items):
                continue
            if any(isinstance(v, float) and not -1e308 < v < 1e308 for v in items):
                continue
            out[key] = list(value) if isinstance(value, tuple) else value
    return out


def _state(module, path, owners):
    out = []
    for trainable_kind, items in (
        ("parameter", module._parameters.items()),
        ("buffer", module._buffers.items()),
    ):
        for name, tensor in items:
            if tensor is None:
                continue
            full = f"{path}.{name}" if path else name
            first = owners.setdefault(id(tensor), full)
            out.append(
                {
                    "name": name,
                    "kind": trainable_kind,
                    "shape": [int(d) for d in tensor.shape],
                    "dtype": str(tensor.dtype)[6:],
                    "count": int(tensor.numel()),
                    "trainable": bool(tensor.requires_grad),
                    "tied_to": first if first != full else None,
                }
            )
    return out


def _modules(model, root):
    owners = {}
    out = []
    truncated = False
    for path, module in model.named_modules():
        if len(out) >= MAX_MODULES:
            truncated = True
            break
        cls = type(module)
        out.append(
            {
                "path": path,
                "type_module": cls.__module__,
                "type_name": cls.__qualname__,
                "source": _class_source(root, cls),
                "attributes": _scalar_attributes(module),
                "state": _state(module, path, owners),
                "inputs": [],
                "outputs": [],
                "calls": 0,
                "entered_via": None,
            }
        )
    return out, truncated


# --------------------------------------------------------------- forward pass


def _forward(model, inputs, modules):
    import torch

    by_path = {m["path"]: m for m in modules}
    for entry in modules:
        entry.update(calls=0, inputs=[], outputs=[])
    handles = []

    def hook(path):
        def record(_module, args, output):
            entry = by_path[path]
            if entry["calls"] == 0:
                entry["inputs"] = _flatten_specs(args)[:64]
                entry["outputs"] = _flatten_specs(output)[:64]
            entry["calls"] += 1

        return record

    for path, module in model.named_modules():
        if path in by_path:
            handles.append(module.register_forward_hook(hook(path)))
    try:
        with torch.no_grad():
            model(*inputs)
    finally:
        for handle in handles:
            handle.remove()


def _is_torch(cls):
    return cls.__module__ == "torch" or cls.__module__.startswith("torch.")


def _route_direct_calls(model, modules):
    """Make directly called methods visible to hooks and tracers.

    Code such as ``self.attn.forward_with_cache(x)`` skips ``Module.__call__``, so
    hooks do not fire and traced ops are credited to the caller. For project
    modules that were not entered in the plain forward pass, route their own
    methods through ``__call__``. The same method body runs with the same
    arguments. Returns a function that undoes the change.
    """
    import torch

    entries = {m["path"]: m for m in modules}
    patched = []

    def wrap(module, entry, name, method):
        def routed(*args, **kwargs):
            if entry.get("_active"):
                return method(*args, **kwargs)
            entry["_active"] = True
            entry["entered_via"] = name
            module.__dict__["forward"] = method
            try:
                return module(*args, **kwargs)
            finally:
                module.__dict__.pop("forward", None)
                entry["_active"] = False

        return routed

    for path, module in model.named_modules():
        entry = entries.get(path)
        if entry is None or entry["calls"] or _is_torch(type(module)):
            continue
        if "forward" in module.__dict__:
            continue
        names = {
            name
            for cls in type(module).__mro__
            if cls is not torch.nn.Module and not _is_torch(cls)
            for name, value in vars(cls).items()
            if inspect.isfunction(value) and not name.startswith("_") and name != "forward"
        }
        for name in names - set(module.__dict__):
            module.__dict__[name] = wrap(module, entry, name, getattr(module, name))
            patched.append((module, name))

    def undo():
        for module, name in patched:
            module.__dict__.pop(name, None)
        for entry in modules:
            entry.pop("_active", None)

    return undo if patched else None


# ------------------------------------------------------------------- tracing


def _argument_text(value):
    import torch

    if isinstance(value, torch.fx.Node):
        return "%" + value.name
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_argument_text(v) for v in value) + "]"
    return str(value)


def _innermost_project_frame(root, trace):
    for path, line in reversed(_FRAME.findall(trace or "")):
        rel = _relative(root, path)
        # torch keeps only frames of functions named forward(). A virtual
        # environment inside the project is not project source.
        if rel is not None and "site-packages" not in rel:
            return {"path": rel, "line_start": int(line), "line_end": None}
    return None


def _value_specs(node):
    if "val" in node.meta:
        return _flatten_specs(node.meta["val"])[:64]
    meta = node.meta.get("tensor_meta")
    if meta is not None and hasattr(meta, "shape"):
        return [{"shape": [int(d) for d in meta.shape], "dtype": str(meta.dtype)[6:]}]
    return []


def _serialize_graph(graph, state_targets, root):
    ops = []
    truncated = False
    for node in graph.nodes:
        if len(ops) >= MAX_OPS:
            truncated = True
            break
        if node.op == "placeholder":
            kind = "state" if node.name in state_targets else "input"
            target = state_targets.get(node.name, str(node.target))
        elif node.op == "output":
            kind, target = "output", "output"
        elif node.op == "get_attr":
            kind, target = "state", str(node.target)
        else:
            kind = "module_call" if node.op == "call_module" else "op"
            target = node.target if isinstance(node.target, str) else None
            if target is None:
                target = str(node.target)
                if target.startswith("<"):
                    target = getattr(node.target, "__name__", target)
        stack = list((node.meta.get("nn_module_stack") or {}).values())
        owner = stack[-1][0] if stack and isinstance(stack[-1], tuple) else ""
        if kind == "module_call":
            owner = target
        text = ", ".join(
            [_argument_text(a) for a in node.args]
            + [f"{k}={_argument_text(v)}" for k, v in node.kwargs.items()]
        )
        ops.append(
            {
                "name": node.name,
                "kind": kind,
                "target": str(target)[:MAX_TEXT],
                "owner": str(owner),
                "inputs": [n.name for n in node.all_input_nodes],
                "outputs": _value_specs(node),
                "arguments": text[:MAX_TEXT],
                "source": _innermost_project_frame(root, node.meta.get("stack_trace")),
            }
        )
    return ops, truncated


def _export(model, inputs, root):
    import torch

    program = torch.export.export(model, tuple(inputs), strict=False)
    user = set(program.graph_signature.user_inputs)
    state = {
        spec.arg.name: str(spec.target)
        for spec in program.graph_signature.input_specs
        if getattr(spec.arg, "name", None) not in user and spec.target is not None
    }
    return _serialize_graph(program.graph, state, root)


def _symbolic_fx(model, inputs, root):
    import torch
    from torch.fx.passes.shape_prop import ShapeProp

    traced = torch.fx.symbolic_trace(model)
    with torch.no_grad():
        ShapeProp(traced).propagate(*inputs)
    return _serialize_graph(traced.graph, {}, root)


def capture(recipe):
    import torch

    root = os.path.realpath(recipe["project_root"])
    result = {
        "capture_version": CAPTURE_VERSION,
        "torch_version": str(torch.__version__),
        "device": recipe["device"],
        "fatal": None,
        "modules": [],
        "modules_truncated": False,
        "forward_ok": False,
        "trace_method": None,
        "ops": [],
        "ops_truncated": False,
        "problems": [],
    }
    model = _build(recipe)
    result["modules"], result["modules_truncated"] = _modules(model, root)
    if not recipe["inputs"]:
        return result

    def problem(stage, exc):
        result["problems"].append({"stage": stage, "message": _short(exc)})

    inputs = [
        torch.zeros(tuple(i["shape"]), dtype=getattr(torch, i["dtype"]), device=recipe["device"])
        for i in recipe["inputs"]
    ]
    try:
        _forward(model, inputs, result["modules"])
        result["forward_ok"] = True
    except Exception as exc:
        problem("forward", exc)
        return result
    undo = _route_direct_calls(model, result["modules"])
    if undo is not None:
        try:
            _forward(model, inputs, result["modules"])
        except Exception as exc:
            undo()
            problem("direct call routing", exc)
            _forward(model, inputs, result["modules"])
            undo = None
    for method, trace in (("torch.export", _export), ("torch.fx", _symbolic_fx)):
        try:
            result["ops"], result["ops_truncated"] = trace(model, inputs, root)
            result["trace_method"] = method
            break
        except Exception as exc:
            problem(method, exc)
    if undo is not None:
        undo()
    return result


def run(recipe, capture_file):
    """Entry point called by the runtime agent."""
    # ``python -I`` leaves the project off sys.path; add only the approved import root.
    sys.path.insert(0, recipe["import_root"])
    try:
        result = capture(recipe)
    except CaptureError as exc:
        result = {
            "capture_version": CAPTURE_VERSION,
            "fatal": {"code": exc.code, "message": str(exc)},
        }
    except ImportError as exc:
        fatal = {"code": "torch_unavailable", "message": _short(exc)}
        result = {"capture_version": CAPTURE_VERSION, "fatal": fatal}
    with open(capture_file, "w", encoding="utf-8") as fh:
        json.dump(result, fh, allow_nan=False)

"""PyTorch training telemetry. Runs ONLY inside an approved training run.

Loaded by file path by the runtime agent before the project's own training
script starts, so it must stay a single file needing only the standard library
and the target's torch (Python 3.9+).

What it reports is what it observed, named for what it is:

- ``backward_value``: mean of the scalar tensors ``.backward()`` was called on
  since the previous optimizer step (usually, but not necessarily, the loss);
  ``backward_calls`` says how many there were.
- ``lr``: learning rate of the optimizer's first parameter group as used by this
  step (read before any scheduler moves it on for the next step).

Steps count completed optimizer steps from 1, so step N here is a script's step N-1
when the script counts from 0.
- ``grad_norm_at_step``: L2 norm of all gradients the optimizer is about to
  apply, so after any clipping the project does.
- ``step_seconds``: wall time since the previous optimizer step (for the first
  step: since the model was first called).

Activation summaries cover the root model and its first two levels of modules,
on the first forward pass after every ``activation_every``-th optimizer step, at
most once per ``MIN_ACTIVATION_INTERVAL`` seconds.
They are statistics over finite values plus NaN and Inf counts; no tensor values
leave the process. Updates are sampled to at most ``MAX_RATE`` per second and
marked ``sampled`` when steps were skipped.
"""

from __future__ import annotations

import math
import time

MAX_RATE = 4.0
"""Training-metric messages per second (the delivery plan's 2-5 updates per second)."""
MIN_ACTIVATION_INTERVAL = 1.0
MAX_STRUCTURE_MODULES = 5000


class StopTraining(BaseException):
    """Raised after the approved number of optimizer steps; a BaseException so
    that ordinary ``except Exception`` blocks in project code do not swallow it."""


def _number(value):
    """JSON has no NaN or infinity, so those travel as strings."""
    value = float(value)
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return value


def _summary(tensor):
    import torch

    data = tensor.detach()
    if not data.is_floating_point():
        data = data.float()
    finite = torch.isfinite(data)
    values = data[finite].double()
    out = {
        "shape": [int(d) for d in tensor.shape],
        "dtype": str(tensor.dtype).replace("torch.", ""),
        "numel": int(tensor.numel()),
        "nan_count": int(torch.isnan(data).sum()),
        "inf_count": int(torch.isinf(data).sum()),
    }
    if values.numel():
        out.update(
            min=float(values.min()),
            max=float(values.max()),
            mean=float(values.mean()),
            std=float(values.std(unbiased=False)),
        )
    return out


class Telemetry:
    def __init__(self, send, recipe):
        self.send = send
        self.stop_after = recipe.get("stop_after_steps")
        self.activation_every = max(1, int(recipe.get("activation_every") or 50))
        self.steps = 0
        self.emitted = 0
        self.skipped = 0
        self.hook_seconds = 0.0
        self.started = time.perf_counter()
        self.last_step_at = self.started
        self.last_emit = 0.0
        self.backward_values = []
        self.grad_norm = None
        self.capture_activations = True
        self.last_capture = 0.0
        self.pending = None
        """The latest step when sampling skipped it; always sent at the end."""
        self.root = None
        self.paths = {}
        self.depth = 0
        self.stopped_at_limit = False
        self.handles = []

    # --------------------------------------------------------------- installs

    def install(self):
        import torch
        from torch.nn.modules import module as module_hooks
        from torch.optim import optimizer as optimizer_hooks

        original_backward = torch.Tensor.backward
        telemetry = self

        def backward(tensor, *args, **kwargs):
            start = time.perf_counter()
            if tensor.numel() == 1:
                telemetry.backward_values.append(float(tensor.detach()))
            telemetry.hook_seconds += time.perf_counter() - start
            return original_backward(tensor, *args, **kwargs)

        torch.Tensor.backward = backward
        self.handles += [
            optimizer_hooks.register_optimizer_step_pre_hook(self._before_step),
            optimizer_hooks.register_optimizer_step_post_hook(self._after_step),
            module_hooks.register_module_forward_pre_hook(self._enter),
            module_hooks.register_module_forward_hook(self._leave),
        ]
        self._restore_backward = lambda: setattr(torch.Tensor, "backward", original_backward)

    def uninstall(self):
        for handle in self.handles:
            handle.remove()
        self._restore_backward()

    # ---------------------------------------------------------------- modules

    def _enter(self, module, _args):
        if self.depth == 0 and self.root is None:
            start = time.perf_counter()
            self._adopt_root(module)
            self.last_step_at = time.perf_counter()
            self.hook_seconds += time.perf_counter() - start
        self.depth += 1

    def _adopt_root(self, root):
        """The first module called from outside any other module is the model."""
        self.root = root
        self.paths = {}
        structure = []
        for path, module in root.named_modules():
            if len(structure) >= MAX_STRUCTURE_MODULES:
                break
            cls = type(module)
            structure.append(
                {
                    "path": path,
                    "type": f"{cls.__module__}.{cls.__qualname__}",
                    "parameters": [
                        [name, [int(d) for d in p.shape]]
                        for name, p in module.named_parameters(recurse=False)
                    ],
                }
            )
            if path.count(".") < 2 or path == "":
                self.paths[id(module)] = path
        self.send(
            "model_structure",
            {"modules": structure, "truncated": len(structure) >= MAX_STRUCTURE_MODULES},
        )

    def _leave(self, module, _args, output):
        self.depth -= 1
        if not self.capture_activations or (
            module is not self.root and id(module) not in self.paths
        ):
            return
        start = time.perf_counter()
        path = self.paths.get(id(module))
        if path is not None:
            import torch

            tensor = output if isinstance(output, torch.Tensor) else None
            if tensor is None and isinstance(output, (tuple, list)) and output:
                tensor = output[0] if isinstance(output[0], torch.Tensor) else None
            if tensor is not None and tensor.device.type != "meta":
                self.send(
                    "activation",
                    {"step": self.steps, "module_path": path, "summary": _summary(tensor)},
                )
        if module is self.root:
            # One forward pass per sampled step is enough.
            self.capture_activations = False
            self.last_capture = time.perf_counter()
        self.hook_seconds += time.perf_counter() - start

    # -------------------------------------------------------------- optimizer

    def _before_step(self, optimizer, _args, _kwargs):
        start = time.perf_counter()
        squares = 0.0
        found = False
        for group in optimizer.param_groups:
            for p in group["params"]:
                if p.grad is not None:
                    squares += float(p.grad.detach().double().pow(2).sum())
                    found = True
        self.grad_norm = (
            math.sqrt(squares)
            if found and math.isfinite(squares)
            else (float("nan") if found else None)
        )
        self.hook_seconds += time.perf_counter() - start

    def _after_step(self, optimizer, _args, _kwargs):
        start = time.perf_counter()
        self.steps += 1
        now = time.perf_counter()
        metrics = {"step_seconds": now - self.last_step_at}
        self.last_step_at = now
        if self.backward_values:
            metrics["backward_value"] = sum(self.backward_values) / len(self.backward_values)
            metrics["backward_calls"] = float(len(self.backward_values))
        if optimizer.param_groups and "lr" in optimizer.param_groups[0]:
            metrics["lr"] = float(optimizer.param_groups[0]["lr"])
        if self.grad_norm is not None:
            metrics["grad_norm_at_step"] = self.grad_norm
        self.backward_values = []
        limit_reached = self.stop_after is not None and self.steps >= self.stop_after
        message = {
            "step": self.steps,
            "metrics": {k: _number(v) for k, v in metrics.items()},
            "sampled": self.skipped > 0,
        }
        if now - self.last_emit >= 1.0 / MAX_RATE or self.steps == 1 or limit_reached:
            self._emit(message, now)
        else:
            self.skipped += 1
            self.pending = message
        if (
            self.steps % self.activation_every == 0
            and now - self.last_capture >= MIN_ACTIVATION_INTERVAL
        ):
            self.capture_activations = True
        self.hook_seconds += time.perf_counter() - start
        if limit_reached:
            self.stopped_at_limit = True
            raise StopTraining()

    def _emit(self, message, now):
        self.send("training_step", message)
        self.emitted += 1
        self.skipped = 0
        self.pending = None
        self.last_emit = now

    def flush(self):
        """Always report the last step, even if sampling skipped it."""
        if self.pending is not None:
            self.pending["sampled"] = True
            self._emit(self.pending, time.perf_counter())

    def summary(self):
        wall = time.perf_counter() - self.started
        return {
            "optimizer_steps": self.steps,
            "metric_messages": self.emitted,
            "hook_seconds": round(self.hook_seconds, 4),
            "wall_seconds": round(wall, 4),
            "stopped_at_limit": self.stopped_at_limit,
        }


def run(recipe, send, train):
    """Install telemetry, call ``train()`` (the project's script), then report."""
    telemetry = Telemetry(send, recipe)
    telemetry.install()
    try:
        train()
    except StopTraining:
        pass
    finally:
        telemetry.uninstall()
        telemetry.flush()
        send("telemetry_summary", telemetry.summary())

"""PyTorch static discovery from source ASTs. Nothing is imported or executed.

Model classes are found by resolving each class's base classes through the
module's import aliases (``import torch.nn as nn``, ``from torch import nn``,
relative imports) and through other project classes, transitively.
"""

import ast
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from adapter_sdk import (
    Classification,
    Discovery,
    DiscoveryKind,
    FileKind,
    ProjectSnapshot,
)
from no_ir import EvidenceKind, Provenance, SourceRef

ADAPTER = "pytorch-static"
ADAPTER_VERSION = "0.1.0"

MODULE_ROOTS = (
    "torch.nn.Module",
    "torch.nn.modules.module.Module",
    "lightning.LightningModule",
    "lightning.pytorch.LightningModule",
    "pytorch_lightning.LightningModule",
)
CONFIG_ROOTS = (
    "transformers.PretrainedConfig",
    "transformers.configuration_utils.PretrainedConfig",
)
MAX_ARG_REPR = 80


def _is_external_module_base(dotted: str) -> bool:
    if dotted in MODULE_ROOTS:
        return True
    if dotted.startswith("torch.nn.") and not dotted.startswith("torch.nn.functional"):
        return dotted.rsplit(".", 1)[-1][:1].isupper()
    return dotted.startswith("transformers.") and dotted.endswith("PreTrainedModel")


def _is_test_path(path: str) -> bool:
    parts = path.split("/")
    name = parts[-1]
    return (
        "tests" in parts[:-1]
        or "test" in parts[:-1]
        or name.startswith("test_")
        or (name.endswith("_test.py"))
    )


def module_name_for(path: str) -> str:
    parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        inner = _dotted(node.value)
        return None if inner is None else f"{inner}.{node.attr}"
    if isinstance(node, ast.Subscript):  # Generic[T] style bases
        return _dotted(node.value)
    return None


@dataclass
class _ClassInfo:
    module: str
    path: str
    node: ast.ClassDef
    bases: list[str]
    """Bases resolved to dotted names where possible (raw text otherwise)."""

    @property
    def qualified(self) -> str:
        return f"{self.module}.{self.node.name}"


@dataclass
class _ModuleInfo:
    name: str
    path: str
    tree: ast.Module
    aliases: dict[str, str] = field(default_factory=dict)


def _aliases(info: _ModuleInfo, is_package: bool) -> None:
    package = info.name if is_package else info.name.rpartition(".")[0]
    for node in ast.walk(info.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    info.aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    info.aliases[top] = top
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                base_parts = (
                    base_parts[: len(base_parts) - (node.level - 1)]
                    if node.level > 1
                    else base_parts
                )
                base = ".".join(p for p in [*base_parts, node.module or ""] if p)
            else:
                base = node.module or ""
            for alias in node.names:
                if alias.name != "*":
                    info.aliases[alias.asname or alias.name] = (
                        f"{base}.{alias.name}" if base else alias.name
                    )


def _resolve(dotted: str, info: _ModuleInfo, local_classes: set[str]) -> str:
    head, _, rest = dotted.partition(".")
    if head in info.aliases:
        target = info.aliases[head]
        return f"{target}.{rest}" if rest else target
    if not rest and head in local_classes:
        return f"{info.name}.{head}"
    return dotted


def _literal(node: ast.expr) -> Any:
    try:
        value = ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        text = ast.unparse(node)
        return {"expr": text if len(text) <= MAX_ARG_REPR else text[:MAX_ARG_REPR] + "…"}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    text = repr(value)
    return {"expr": text if len(text) <= MAX_ARG_REPR else text[:MAX_ARG_REPR] + "…"}


def _source(info: _ClassInfo | _ModuleInfo, node: ast.AST) -> SourceRef:
    return SourceRef(
        path=info.path,
        line_start=getattr(node, "lineno", None),
        line_end=getattr(node, "end_lineno", None),
    )


class StaticDiscoverer:
    def __init__(self, snapshot: ProjectSnapshot, captured_at: datetime) -> None:
        self.snapshot = snapshot
        self.captured_at = captured_at
        self.modules: dict[str, _ModuleInfo] = {}
        self.classes: dict[str, _ClassInfo] = {}

    def _prov(self, source: SourceRef, detail: str) -> list[Provenance]:
        return [
            Provenance(
                kind=EvidenceKind.STATIC,
                method="ast",
                adapter=ADAPTER,
                adapter_version=ADAPTER_VERSION,
                source=source,
                captured_at=self.captured_at,
                detail=detail,
            )
        ]

    def _load(self) -> None:
        for f in self.snapshot.files_of_kind(FileKind.SOURCE, "python"):
            if not f.readable or not f.path.endswith(".py"):
                continue
            tree = self.snapshot.parse_python(f.path)
            if tree is None:
                continue
            name = module_name_for(f.path)
            info = _ModuleInfo(name=name, path=f.path, tree=tree)
            _aliases(info, f.path.endswith("__init__.py"))
            self.modules[name] = info
        for info in self.modules.values():
            local = {n.name for n in info.tree.body if isinstance(n, ast.ClassDef)}
            for node in info.tree.body:
                if isinstance(node, ast.ClassDef):
                    bases = [
                        _resolve(d, info, local) if (d := _dotted(b)) else ast.unparse(b)
                        for b in node.bases
                    ]
                    cls = _ClassInfo(module=info.name, path=info.path, node=node, bases=bases)
                    self.classes[cls.qualified] = cls

    def _project_class(self, dotted: str) -> _ClassInfo | None:
        if dotted in self.classes:
            return self.classes[dotted]
        # ``from pkg import Name`` where pkg/__init__ re-exports from a submodule.
        module, _, name = dotted.rpartition(".")
        info = self.modules.get(module)
        if info and name in info.aliases and info.aliases[name] != dotted:
            return self._project_class(info.aliases[name])
        return None

    def _is_module(
        self, cls: _ClassInfo, stack: frozenset[str] = frozenset()
    ) -> tuple[bool, list[str]]:
        """Return (is nn.Module subclass, inheritance chain to the external root)."""
        if cls.qualified in stack:
            return False, []
        for base in cls.bases:
            if _is_external_module_base(base):
                return True, [base]
            parent = self._project_class(base)
            if parent is not None:
                ok, chain = self._is_module(parent, stack | {cls.qualified})
                if ok:
                    return True, [parent.qualified, *chain]
        return False, []

    def _init(self, cls: _ClassInfo) -> ast.FunctionDef | None:
        return next(
            (n for n in cls.node.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"),
            None,
        )

    def _canonical(self, dotted: str) -> str:
        """Map re-exported project names (``pkg.Name``) to their defining class."""
        target = self._project_class(dotted)
        return target.qualified if target is not None else dotted

    def _module_kind(self, call: str) -> bool | None:
        """True if ``call`` constructs an nn.Module, False if known not to, None if unknown."""
        if call in ("torch.nn.Parameter", "torch.nn.parameter.Parameter"):
            return False
        if _is_external_module_base(call):
            return True
        target = self._project_class(call)
        if target is not None:
            return self._is_module(target)[0]
        return None

    def _attribute_calls(self, cls: _ClassInfo) -> tuple[list[dict[str, Any]], set[str]]:
        """``self.x = Call(...)`` assignments in __init__, plus every call made in __init__."""
        info = self.modules[cls.module]
        local = {n.name for n in info.tree.body if isinstance(n, ast.ClassDef)}
        init = self._init(cls)
        if init is None:
            return [], set()
        out: list[dict[str, Any]] = []
        all_calls: set[str] = set()
        for node in ast.walk(init):
            if isinstance(node, ast.Call) and (func := _dotted(node.func)):
                all_calls.add(self._canonical(_resolve(func, info, local)))
            targets: list[ast.expr] = []
            value: ast.expr | None = None
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            for target in targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                    and isinstance(value, ast.Call)
                    and (func := _dotted(value.func))
                ):
                    call = self._canonical(_resolve(func, info, local))
                    out.append(
                        {
                            "attribute": target.attr,
                            "call": call,
                            "constructs_module": self._module_kind(call),
                            "line": node.lineno,
                            "args": [_literal(a) for a in value.args],
                            "kwargs": {k.arg: _literal(k.value) for k in value.keywords if k.arg},
                        }
                    )
        return out, all_calls

    def _signature(self, cls: _ClassInfo) -> list[dict[str, Any]]:
        init = self._init(cls)
        if init is None:
            return []
        args = init.args.posonlyargs + init.args.args + init.args.kwonlyargs
        return [
            {"name": a.arg, "annotation": ast.unparse(a.annotation) if a.annotation else None}
            for a in args
            if a.arg != "self"
        ]

    def discover(self) -> list[Discovery]:
        self._load()
        found: list[Discovery] = []
        model_classes: list[tuple[_ClassInfo, list[str]]] = []
        for cls in self.classes.values():
            ok, chain = self._is_module(cls)
            if ok:
                model_classes.append((cls, chain))

        used_names: set[str] = set()
        details_by_class: dict[str, dict[str, Any]] = {}
        for cls, chain in model_classes:
            subs, calls = self._attribute_calls(cls)
            used_names.update(calls)
            details_by_class[cls.qualified] = {
                "bases": cls.bases,
                "inheritance_chain": chain,
                "has_forward": any(
                    isinstance(n, ast.FunctionDef) and n.name == "forward" for n in cls.node.body
                ),
                "init_parameters": self._signature(cls),
                "init_attribute_calls": subs,
                "in_tests": _is_test_path(cls.path),
            }

        for cls, _chain in model_classes:
            details = details_by_class[cls.qualified]
            details["used_as_submodule"] = cls.qualified in used_names
            notes = [
                "init_attribute_calls lists literal `self.x = Call(...)` assignments in __init__."
                " Container contents (ModuleList comprehensions, loops) and dynamic construction"
                " are not expanded statically; structural inspection will capture them."
            ]
            if not details["has_forward"]:
                notes.append("No forward() defined directly on this class.")
            found.append(
                Discovery(
                    kind=DiscoveryKind.MODEL_CLASS,
                    name=cls.node.name,
                    qualified_name=cls.qualified,
                    framework="pytorch",
                    source=_source(cls, cls.node),
                    classification=Classification.DIRECT,
                    provenance=self._prov(
                        _source(cls, cls.node), "nn.Module subclass via base resolution"
                    ),
                    details=details,
                    notes=notes,
                )
            )

        found += self._config_classes()
        found += self._scripts()
        return found

    def _config_classes(self) -> list[Discovery]:
        out = []
        for cls in self.classes.values():
            direct = any(b in CONFIG_ROOTS for b in cls.bases)
            is_dataclass = any(
                (_dotted(d.func) if isinstance(d, ast.Call) else _dotted(d))
                in ("dataclass", "dataclasses.dataclass")
                for d in cls.node.decorator_list
            )
            if not direct and not (is_dataclass and cls.node.name.endswith("Config")):
                continue
            fields = [
                {
                    "name": n.target.id,
                    "annotation": ast.unparse(n.annotation),
                    "default": _literal(n.value) if n.value is not None else None,
                }
                for n in cls.node.body
                if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
            ]
            source = _source(cls, cls.node)
            out.append(
                Discovery(
                    kind=DiscoveryKind.CONFIG_CLASS,
                    name=cls.node.name,
                    qualified_name=cls.qualified,
                    framework="huggingface" if direct else None,
                    source=source,
                    classification=Classification.DIRECT if direct else Classification.HEURISTIC,
                    provenance=self._prov(
                        source,
                        "PretrainedConfig subclass" if direct else "dataclass named *Config",
                    ),
                    details={"fields": fields},
                )
            )
        return out

    def _scripts(self) -> list[Discovery]:
        """Training/inference scripts by usage patterns in files that import torch (heuristic)."""
        out = []
        for info in self.modules.values():
            if "torch" not in {v.split(".", 1)[0] for v in info.aliases.values()}:
                continue
            calls: set[str] = set()
            lines: dict[str, int] = {}
            for node in ast.walk(info.tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    calls.add(node.func.attr)
                    lines.setdefault(node.func.attr, node.lineno)
                elif isinstance(node, ast.withitem) and (
                    d := _dotted(
                        node.context_expr.func
                        if isinstance(node.context_expr, ast.Call)
                        else node.context_expr
                    )
                ):
                    resolved = _resolve(d, info, set())
                    calls.add(resolved)
                    lines.setdefault(resolved, getattr(node.context_expr, "lineno", 1))
            training = {"backward", "step"} <= calls or (
                "zero_grad" in calls and "backward" in calls
            )
            inference = bool(calls & {"torch.no_grad", "torch.inference_mode", "generate"})
            for kind, hit, signals in (
                (DiscoveryKind.TRAINING_SCRIPT, training, ["backward", "step", "zero_grad"]),
                (
                    DiscoveryKind.INFERENCE_SCRIPT,
                    inference and not training,
                    ["torch.no_grad", "torch.inference_mode", "generate"],
                ),
            ):
                if not hit:
                    continue
                matched = [s for s in signals if s in calls]
                source = SourceRef(path=info.path, line_start=min(lines[s] for s in matched))
                out.append(
                    Discovery(
                        kind=kind,
                        name=info.path.rsplit("/", 1)[-1],
                        qualified_name=info.name,
                        framework="pytorch",
                        source=source,
                        classification=Classification.HEURISTIC,
                        provenance=self._prov(source, "usage patterns: " + ", ".join(matched)),
                        details={"signals": matched},
                    )
                )
        return out

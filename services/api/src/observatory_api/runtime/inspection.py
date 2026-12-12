"""Build an inspection recipe from a client request (Security.md §5).

The client may only name classes the static scan discovered, plain JSON
arguments and config files inside the project. The server resolves all of it
into literal values, so the approval covers exactly what will be constructed.
"""

import hashlib
import json
import tomllib
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from adapter_sdk import DiscoveryKind
from observatory_scanner import DiscoveryReport
from observatory_scanner.scanner import is_sensitive_path

MAX_CONFIG_BYTES = 1024 * 1024
MAX_RECIPE_BYTES = 16 * 1024
"""The recipe travels on the command line, which Windows limits to 32 KiB."""
MAX_DEPTH = 16

DType = Literal["int64", "int32", "float32", "float16", "bfloat16", "bool"]


class InputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    shape: Annotated[
        list[Annotated[int, Field(strict=True, ge=1, le=1_000_000)]], Field(max_length=8)
    ]
    dtype: DType


class InspectionTarget(BaseModel):
    """Which discovered class to build, with what, and the example input shapes.

    ``arguments`` holds keyword arguments. Two special objects are allowed:

    - ``{"$config": {"file": "configs/debug.yaml", "key": "model"}}``
    - ``{"$construct": {"source_path": ..., "class_name": ..., "arguments": {...}}}``
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    source_path: Annotated[str, Field(min_length=1, max_length=1024)]
    class_name: Annotated[str, Field(min_length=1, max_length=256)]
    arguments: dict[str, JsonValue] = Field(default_factory=dict)
    inputs: Annotated[list[InputSpec], Field(max_length=16)] = Field(default_factory=list)
    device: Literal["meta", "cpu"] = "meta"
    """``meta`` allocates no weights and computes no values; only shapes propagate."""


class ConfigSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    file: str
    key: str | None
    sha256: str


class Recipe(BaseModel):
    """Literal, fully resolved instructions passed to the capture script."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    project_root: str
    import_root: str
    module: str
    class_name: str
    source_path: str
    arguments: dict[str, JsonValue]
    inputs: list[InputSpec]
    device: str
    config_sources: list[ConfigSource]

    def model_id(self) -> str:
        """Identifies this instance: the class plus what it was constructed with."""
        arguments = json.dumps(self.arguments, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(arguments.encode("utf-8")).hexdigest()[:12]
        return f"{self.source_path}:{self.class_name}#{digest}"


class RecipeError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _read_config(root: Path, file: str, key: str | None) -> tuple[Any, ConfigSource]:
    rel = PurePosixPath(file)
    if rel.is_absolute() or ".." in rel.parts or "\\" in file or ":" in file:
        raise RecipeError("invalid_config_file", "config file must be relative to the project root")
    path = root / rel
    if is_sensitive_path(rel.as_posix()):
        raise RecipeError("invalid_config_file", "refusing to read a sensitive file")
    if path.resolve() != path or not path.is_file():
        raise RecipeError("invalid_config_file", f"{file} is not a regular file in the project")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise RecipeError("invalid_config_file", f"{file} is too large")
    raw = path.read_bytes()
    try:
        match path.suffix.lower():
            case ".yaml" | ".yml":
                data = yaml.safe_load(raw)
            case ".json":
                data = json.loads(raw)
            case ".toml":
                data = tomllib.loads(raw.decode("utf-8"))
            case _:
                raise RecipeError("invalid_config_file", "use a YAML, JSON or TOML config file")
    except (yaml.YAMLError, ValueError) as exc:
        if isinstance(exc, RecipeError):
            raise
        raise RecipeError("invalid_config_file", f"{file} could not be parsed") from exc
    for part in key.split(".") if key else ():
        if not isinstance(data, dict) or part not in data:
            raise RecipeError("invalid_config_file", f"{file} has no key {key!r}")
        data = data[part]
    return data, ConfigSource(file=file, key=key, sha256=hashlib.sha256(raw).hexdigest())


class _Builder:
    def __init__(self, root: Path, import_root: Path, report: DiscoveryReport) -> None:
        self.root, self.import_root = root, import_root
        self.sources: list[ConfigSource] = []
        kinds = (DiscoveryKind.MODEL_CLASS, DiscoveryKind.CONFIG_CLASS)
        self.known = {
            (d.source.path, d.name): d.kind for d in report.discoveries if d.kind in kinds
        }

    def module_for(self, source_path: str, class_name: str, *, model: bool) -> str:
        kind = self.known.get((source_path, class_name))
        if kind is None or (model and kind is not DiscoveryKind.MODEL_CLASS):
            raise RecipeError(
                "target_not_discovered",
                f"{class_name} in {source_path} is not a class found by the latest scan",
            )
        try:
            rel = (self.root / source_path).relative_to(self.import_root)
        except ValueError:
            raise RecipeError(
                "target_not_importable", f"{source_path} is outside the working directory"
            ) from None
        parts = list(rel.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if not parts or not all(p.isidentifier() for p in parts):
            raise RecipeError("target_not_importable", f"{source_path} is not an importable module")
        return ".".join(parts)

    def value(self, value: Any, depth: int = 0) -> Any:
        if depth > MAX_DEPTH:
            raise RecipeError("invalid_arguments", "arguments are nested too deeply")
        if isinstance(value, list):
            return [self.value(v, depth + 1) for v in value]
        if not isinstance(value, dict):
            return value
        special = [k for k in value if k.startswith("$")]
        if not special:
            return {k: self.value(v, depth + 1) for k, v in value.items()}
        if len(value) != 1 or special[0] not in ("$config", "$construct"):
            raise RecipeError("invalid_arguments", f"unsupported argument object {special[0]!r}")
        spec = value[special[0]]
        if special[0] == "$config":
            if not isinstance(spec, dict) or not {"file"} <= set(spec) <= {"file", "key"}:
                raise RecipeError("invalid_arguments", "$config needs 'file' and optional 'key'")
            data, source = _read_config(self.root, str(spec["file"]), spec.get("key"))
            self.sources.append(source)
            return self.literal(data)
        if not isinstance(spec, dict) or not {"source_path", "class_name"} <= set(spec) <= {
            "source_path",
            "class_name",
            "arguments",
        }:
            raise RecipeError("invalid_arguments", "$construct needs source_path and class_name")
        path, name = str(spec["source_path"]), str(spec["class_name"])
        return {
            "$construct": {
                "module": self.module_for(path, name, model=False),
                "class_name": name,
                "arguments": self.arguments(spec.get("arguments", {}), depth + 1),
            }
        }

    def literal(self, value: Any, depth: int = 0) -> Any:
        """Config file contents are plain data: no ``$`` objects, JSON types only."""
        if depth > MAX_DEPTH:
            raise RecipeError("invalid_config_file", "config values are nested too deeply")
        if isinstance(value, dict):
            if any(not isinstance(k, str) or k.startswith("$") for k in value):
                raise RecipeError("invalid_config_file", "config keys must be plain strings")
            return {k: self.literal(v, depth + 1) for k, v in value.items()}
        if isinstance(value, list):
            return [self.literal(v, depth + 1) for v in value]
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        raise RecipeError("invalid_config_file", f"unsupported value {type(value).__name__}")

    def arguments(self, value: Any, depth: int = 0) -> dict[str, Any]:
        resolved = self.value(value, depth)
        if not isinstance(resolved, dict) or "$construct" in resolved:
            raise RecipeError("invalid_arguments", "arguments must be a mapping of keywords")
        if not all(k.isidentifier() for k in resolved):
            raise RecipeError("invalid_arguments", "argument names must be identifiers")
        return resolved


def build_recipe(
    target: InspectionTarget, root: Path, working_dir: Path, report: DiscoveryReport
) -> Recipe:
    builder = _Builder(root, working_dir, report)
    recipe = Recipe(
        project_root=str(root),
        import_root=str(working_dir),
        module=builder.module_for(target.source_path, target.class_name, model=True),
        class_name=target.class_name,
        source_path=target.source_path,
        arguments=builder.arguments(target.arguments),
        inputs=target.inputs,
        device=target.device,
        config_sources=builder.sources,
    )
    if len(recipe.model_dump_json().encode("utf-8")) > MAX_RECIPE_BYTES:
        raise RecipeError("recipe_too_large", f"resolved arguments exceed {MAX_RECIPE_BYTES} bytes")
    return recipe

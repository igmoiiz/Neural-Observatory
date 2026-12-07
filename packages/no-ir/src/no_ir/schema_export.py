"""Export the NO-IR JSON Schema (ADR 0004).

Run ``uv run python -m no_ir.schema_export`` to regenerate the committed file.
"""

import json
from pathlib import Path
from typing import Any

from no_ir.models import ArchitectureGraph
from no_ir.version import SCHEMA_VERSION

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"


def build_json_schema() -> dict[str, Any]:
    schema = ArchitectureGraph.model_json_schema(mode="validation")
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"no-ir-{SCHEMA_VERSION}.schema.json"
    schema["title"] = f"NO-IR ArchitectureGraph {SCHEMA_VERSION}"
    return schema


def schema_path(version: str = SCHEMA_VERSION) -> Path:
    return SCHEMA_DIR / f"no-ir-{version}.schema.json"


def write_json_schema() -> Path:
    path = schema_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_json_schema(), indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    print(write_json_schema())

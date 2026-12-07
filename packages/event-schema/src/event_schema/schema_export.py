"""Export the event JSON Schema (ADR 0004).

Run ``uv run python -m event_schema.schema_export`` to regenerate the committed file.
"""

import json
from pathlib import Path
from typing import Any

from event_schema.models import EVENT_ADAPTER, EVENT_SCHEMA_VERSION

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"


def build_json_schema() -> dict[str, Any]:
    schema = EVENT_ADAPTER.json_schema(mode="validation")
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"events-{EVENT_SCHEMA_VERSION}.schema.json"
    schema["title"] = f"Neural Observatory runtime event {EVENT_SCHEMA_VERSION}"
    return schema


def schema_path(version: str = EVENT_SCHEMA_VERSION) -> Path:
    return SCHEMA_DIR / f"events-{version}.schema.json"


def write_json_schema() -> Path:
    path = schema_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_json_schema(), indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    print(write_json_schema())

# no-ir

The Neural Observatory Intermediate Representation: a versioned Pydantic
schema for evidence-backed architecture graphs.

- `no_ir.models`: graph, node, edge, tensor, provenance and limitation models.
- `no_ir.validation`: graph integrity checks. These run automatically when an
  `ArchitectureGraph` is built.
- `no_ir.ids`: deterministic node and edge IDs.
- `no_ir.version`: the schema version and the compatibility rule.
- `no_ir.schema_export`: JSON Schema export (`schema/no-ir-<version>.schema.json`).

Regenerate the committed JSON Schema after changing a model:

```
uv run python -m no_ir.schema_export
```

Run the tests from the repository root:

```
uv run pytest
```

The test graphs in `tests/conftest.py` are hand-built **schema test data**.
They are not golden graphs extracted from a real model.

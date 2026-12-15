"""Dev/test-only: serve the real API with schema-test graphs stored through ``save_graph``.

The graphs here are hand-built **schema test data**, not golden graphs and not
captured from any model. Their provenance says so in ``detail``. They exist to
exercise the UI against the real API (Rules.md §9, frontend and e2e tests).

Usage (from the repository root):

    uv run python apps/web/e2e/fixture_api.py write   # regenerate the committed JSON
    uv run python apps/web/e2e/fixture_api.py check   # fail if the JSON is stale
    uv run python apps/web/e2e/fixture_api.py serve   # temp DB, loopback, port from env

``serve`` always uses a fresh temporary SQLite database, never the user's
``~/.neural-observatory`` database. The port comes from ``NEURAL_OBSERVATORY_PORT``
(default 8799, so it does not collide with a real API on 8765).
"""

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from no_ir import (
    ArchitectureEdge,
    ArchitectureGraph,
    ArchitectureNode,
    EdgeType,
    EvidenceKind,
    GraphLevel,
    Limitation,
    LimitationCode,
    LimitationTarget,
    NodeKind,
    ParameterSpec,
    Provenance,
    SourceRef,
    TensorSpec,
    edge_id,
    node_id,
)

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "test" / "fixtures"
PARTIAL_PATH = FIXTURE_DIR / "schema-test-partial-graph.json"
COMPLETE_PATH = FIXTURE_DIR / "schema-test-complete-graph.json"
PLACEHOLDER_PROJECT = "schema-test-project"
DEFAULT_E2E_PORT = 8799
E2E_WEB_PORT = 3100
"""Must match WEB_PORT in playwright.config.ts."""

CAPTURED_AT = datetime(2026, 12, 7, tzinfo=UTC)
NOTE = (
    "Schema test data for UI tests; hand-built, not captured from a model. "
    "Evidence kinds are varied on purpose to exercise the UI."
)


def prov(
    kind: EvidenceKind = EvidenceKind.USER_DEFINED, source: SourceRef | None = None
) -> Provenance:
    return Provenance(
        kind=kind,
        method="hand_built_fixture",
        adapter="schema-test-data",
        adapter_version="0.1.0",
        captured_at=CAPTURED_AT,
        source=source,
        detail=NOTE,
    )


def build_partial_graph() -> ArchitectureGraph:
    """A tiny transformer-shaped graph with hierarchy, gaps and limitations."""
    model = "schema-test-tiny-lm"

    def nid(kind: NodeKind, path: str) -> str:
        return node_id(model, kind, path)

    root = nid(NodeKind.MODULE, "")
    inp = nid(NodeKind.SYNTHETIC, "input_ids")
    embed = nid(NodeKind.MODULE, "embed")
    block = nid(NodeKind.MODULE, "blocks.0")
    norm = nid(NodeKind.MODULE, "blocks.0.norm")
    attn = nid(NodeKind.MODULE, "blocks.0.attn")
    add = nid(NodeKind.OP, "blocks.0.add")
    fc1 = nid(NodeKind.MODULE, "blocks.0.mlp.fc1")
    act = nid(NodeKind.MODULE, "blocks.0.mlp.act")
    fc2 = nid(NodeKind.MODULE, "blocks.0.mlp.fc2")
    rope = nid(NodeKind.MODULE, "rope")
    head = nid(NodeKind.MODULE, "lm_head")
    out = nid(NodeKind.SYNTHETIC, "logits")

    hidden = TensorSpec(shape=["batch", "seq", 16], dtype="float32")
    static_src = SourceRef(path="tiny_lm/model.py", line_start=12, line_end=40)
    nodes = [
        ArchitectureNode(
            id=root,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="TinyLM",
            qualified_path="",
            operation="module",
            category="Container",
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=inp,
            id_stable=True,
            kind=NodeKind.SYNTHETIC,
            name="input_ids",
            parent_id=root,
            operation="input",
            category="Input",
            outputs=[TensorSpec(name="input_ids", shape=["batch", "seq"], dtype="int64")],
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=embed,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="embed",
            qualified_path="embed",
            parent_id=root,
            operation="embedding",
            category="Embedding",
            inputs=[TensorSpec(shape=["batch", "seq"], dtype="int64")],
            outputs=[hidden],
            parameters=[
                ParameterSpec(
                    name="weight", shape=[100, 16], dtype="float32", count=1600, trainable=True
                ),
            ],
            attributes={"num_embeddings": 100, "embedding_dim": 16},
            provenance=[
                prov(EvidenceKind.STRUCTURAL),
                prov(EvidenceKind.STATIC, source=static_src),
            ],
        ),
        ArchitectureNode(
            id=block,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="blocks.0",
            qualified_path="blocks.0",
            parent_id=root,
            operation="module",
            category="TransformerBlock",
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=norm,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="norm",
            qualified_path="blocks.0.norm",
            parent_id=block,
            operation="layer_norm",
            category="Normalization",
            inputs=[hidden],
            outputs=[hidden],
            parameters=[ParameterSpec(name="weight", shape=[16], dtype="float32", count=16)],
            attributes={"eps": 1e-5},
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=attn,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="attn",
            qualified_path="blocks.0.attn",
            parent_id=block,
            operation="multi_head_attention",
            category="Attention",
            inputs=[hidden],
            outputs=[hidden],
            attributes={"num_heads": 2, "causal": True},
            provenance=[prov(EvidenceKind.TRACED)],
        ),
        ArchitectureNode(
            id=add,
            id_stable=True,
            kind=NodeKind.OP,
            name="add",
            qualified_path="blocks.0.add",
            parent_id=block,
            operation="add",
            category="Residual",
            inputs=[hidden, hidden],
            outputs=[hidden],
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=fc1,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="fc1",
            qualified_path="blocks.0.mlp.fc1",
            parent_id=block,
            operation="linear",
            category="Linear",
            inputs=[hidden],
            outputs=[TensorSpec(shape=["batch", "seq", 64], dtype="float32")],
            parameters=[
                ParameterSpec(name="weight", shape=[64, 16], dtype="float32", count=1024),
                ParameterSpec(name="bias", shape=[64], dtype="float32", count=64),
            ],
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=act,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="act",
            qualified_path="blocks.0.mlp.act",
            parent_id=block,
            operation="gelu",
            category="Activation",
            provenance=[prov(EvidenceKind.RUNTIME)],
        ),
        ArchitectureNode(
            id=fc2,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="fc2",
            qualified_path="blocks.0.mlp.fc2",
            parent_id=block,
            operation="linear",
            category="Linear",
            outputs=[hidden],
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=rope,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="rope",
            qualified_path="rope",
            parent_id=root,
            operation="rotary_embedding",
            category="custom:RotaryEmbedding",
            confidence=0.6,
            provenance=[prov(EvidenceKind.INFERRED)],
        ),
        ArchitectureNode(
            id=head,
            id_stable=True,
            kind=NodeKind.MODULE,
            name="lm_head",
            qualified_path="lm_head",
            parent_id=root,
            operation="linear",
            category="Linear",
            inputs=[TensorSpec(shape=None)],
            outputs=[TensorSpec(shape=["batch", "seq", None], dtype="float32")],
            provenance=[prov()],
        ),
        ArchitectureNode(
            id=out,
            id_stable=True,
            kind=NodeKind.SYNTHETIC,
            name="logits",
            parent_id=root,
            operation="output",
            category="Output",
            provenance=[prov()],
        ),
    ]

    def edge(src: str, dst: str, **kw: object) -> ArchitectureEdge:
        return ArchitectureEdge(
            id=edge_id(src, None, dst, None), source=src, target=dst, provenance=[prov()], **kw
        )  # type: ignore[arg-type]

    residual = edge(embed, add, edge_type=EdgeType.RESIDUAL, tensor=hidden)
    edges = [
        edge(inp, embed, tensor=TensorSpec(shape=["batch", "seq"], dtype="int64")),
        edge(embed, norm, tensor=hidden),
        edge(norm, attn),
        edge(rope, attn, edge_type=EdgeType.CONTROL),
        edge(attn, add),
        residual,
        edge(add, fc1),
        edge(fc1, act),
        edge(act, fc2),
        edge(fc2, head),
        edge(head, out),
    ]
    return ArchitectureGraph(
        id="schema-test-partial",
        project_id=PLACEHOLDER_PROJECT,
        model_id=model,
        framework="pytorch",
        framework_version=None,
        level=GraphLevel.MODEL,
        nodes=nodes,
        edges=edges,
        limitations=[
            Limitation(
                code=LimitationCode.DYNAMIC_CONTROL_FLOW,
                message="Schema test: a data-dependent branch in forward() was not captured.",
            ),
            Limitation(
                code=LimitationCode.MISSING_SHAPE,
                target_kind=LimitationTarget.NODE,
                target_id=head,
                message="Schema test: input shape and vocab size unknown.",
            ),
            Limitation(
                code=LimitationCode.MISSING_SOURCE_MAPPING,
                target_kind=LimitationTarget.EDGE,
                target_id=residual.id,
                message="Schema test: residual edge has no source line.",
            ),
        ],
        is_complete=False,
        metadata={"fixture": "schema test data, not a golden graph"},
    )


def build_complete_graph() -> ArchitectureGraph:
    model = "schema-test-mlp"
    a = node_id(model, NodeKind.SYNTHETIC, "x")
    b = node_id(model, NodeKind.MODULE, "fc")
    c = node_id(model, NodeKind.SYNTHETIC, "y")
    return ArchitectureGraph(
        id="schema-test-complete",
        project_id=PLACEHOLDER_PROJECT,
        model_id=model,
        framework="pytorch",
        level=GraphLevel.MODEL,
        nodes=[
            ArchitectureNode(
                id=a,
                id_stable=True,
                kind=NodeKind.SYNTHETIC,
                name="x",
                operation="input",
                category="Input",
                outputs=[TensorSpec(shape=["batch", 2], dtype="float32")],
                provenance=[prov()],
            ),
            ArchitectureNode(
                id=b,
                id_stable=True,
                kind=NodeKind.MODULE,
                name="fc",
                qualified_path="fc",
                operation="linear",
                category="Linear",
                parameters=[ParameterSpec(name="weight", shape=[1, 2], count=2)],
                provenance=[prov()],
            ),
            ArchitectureNode(
                id=c,
                id_stable=True,
                kind=NodeKind.SYNTHETIC,
                name="y",
                operation="output",
                category="Output",
                provenance=[prov()],
            ),
        ],
        edges=[
            ArchitectureEdge(id=edge_id(a, None, b, None), source=a, target=b, provenance=[prov()]),
            ArchitectureEdge(id=edge_id(b, None, c, None), source=b, target=c, provenance=[prov()]),
        ],
        is_complete=True,
        metadata={"fixture": "schema test data, not a golden graph"},
    )


def render(graph: ArchitectureGraph) -> str:
    return json.dumps(graph.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


FIXTURES = {PARTIAL_PATH: build_partial_graph, COMPLETE_PATH: build_complete_graph}


def write() -> None:
    for path, build in FIXTURES.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render(build()), encoding="utf-8", newline="\n")
        print(path)


def check() -> int:
    stale = [p for p, build in FIXTURES.items() if p.read_text("utf-8") != render(build())]
    for path in stale:
        print(f"{path} is stale; run: uv run python apps/web/e2e/fixture_api.py write")
    return 1 if stale else 0


def serve() -> None:
    import uvicorn

    from observatory_api.app import create_app
    from observatory_api.db import upgrade_database
    from observatory_api.graph_store import save_graph
    from observatory_api.orm import Project
    from observatory_api.settings import LOOPBACK_HOST, Settings

    port = int(os.environ.get("NEURAL_OBSERVATORY_PORT", DEFAULT_E2E_PORT))
    workdir = Path(tempfile.mkdtemp(prefix="no-web-e2e-"))
    database_url = f"sqlite:///{(workdir / 'e2e.db').as_posix()}"
    upgrade_database(database_url)
    app = create_app(
        Settings(
            database_url=database_url,
            port=port,
            environments_dir=str(workdir / "envs"),
            allowed_origins=(f"http://{LOOPBACK_HOST}:{E2E_WEB_PORT}",),
        )
    )

    with app.state.sessionmaker() as session:
        roots = {name: workdir / name for name in ("schema-test-repo", "empty-repo")}
        for root in roots.values():
            root.mkdir()
        demo = Project(name="Schema test project", root_path=str(roots["schema-test-repo"]))
        empty = Project(name="Empty project", root_path=str(roots["empty-repo"]))
        session.add_all([demo, empty])
        session.commit()
        for path in FIXTURES:
            graph = ArchitectureGraph.model_validate_json(path.read_text("utf-8"))
            save_graph(session, demo.id, graph.model_copy(update={"project_id": demo.id}))

    print(f"fixture API on http://{LOOPBACK_HOST}:{port} (db {database_url})", flush=True)
    uvicorn.run(app, host=LOOPBACK_HOST, port=port, log_level="warning")


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else ""
    if command == "write":
        write()
        return 0
    if command == "check":
        return check()
    if command == "serve":
        serve()
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

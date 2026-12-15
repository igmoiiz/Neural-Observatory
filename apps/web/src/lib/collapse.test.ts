import { partialGraph } from "../../test/fixtures";
import { ancestors, displayName, expandableIds, initialExpansion, visibleGraph } from "./collapse";
import type { Edge, Graph, Node } from "./graph";

const provenance = partialGraph().nodes[0]!.provenance;

function node(id: string, parent: string | null, category = "Linear"): Node {
  return {
    id, id_stable: true, kind: "module", name: id, qualified_path: id, parent_id: parent,
    operation: "x", category, inputs: [], outputs: [], parameters: [], attributes: {}, provenance,
  };
}

function edge(source: string, target: string, edge_type: Edge["edge_type"] = "data"): Edge {
  return { id: `${source}-${target}-${edge_type}`, source, target, edge_type, attributes: {}, provenance };
}

// in -> [a1 -> a2] => [b1 -> b2], with two data edges and one residual edge from a to b.
const graph: Graph = {
  ...partialGraph(),
  limitations: [],
  nodes: [
    node("in", null, "Input"),
    node("root", null, "Container"),
    node("a", "root", "TransformerBlock"), node("a1", "a"), node("a2", "a"),
    node("b", "root", "TransformerBlock"), node("b1", "b"), node("b2", "b"),
  ],
  edges: [edge("in", "a1"), edge("a1", "a2"), edge("a1", "b1"), edge("a2", "b2"), edge("a1", "b2", "residual"), edge("b1", "b2")],
};
const summary = (expanded: string[]) => {
  const v = visibleGraph(graph, new Set(expanded));
  return {
    nodes: v.nodes.map((n) => n.id),
    edges: v.edges.map((e) => `${e.source}>${e.target}:${e.edge_type}:${e.members.length}`),
  };
};

describe("visibleGraph", () => {
  it("changes nothing when everything is expanded", () => {
    const v = visibleGraph(graph, expandableIds(graph));
    expect(v.nodes).toEqual(graph.nodes);
    expect(v.edges.map((e) => e.id)).toEqual(graph.edges.map((e) => e.id));
  });

  it("lifts edges to collapsed blocks, groups them by type and hides internal ones", () => {
    expect(summary(["root"])).toEqual({
      nodes: ["in", "root", "a", "b"],
      edges: ["in>a:data:1", "a>b:data:2", "a>b:residual:1"],
    });
  });

  it("hides everything inside a collapsed ancestor, even if inner blocks are open", () => {
    expect(summary(["a", "b"])).toEqual({ nodes: ["in", "root"], edges: ["in>root:data:1"] });
  });

  it("never loses a recorded edge between different visible boxes", () => {
    const v = visibleGraph(graph, new Set(["root", "a"]));
    const drawn = v.edges.flatMap((e) => e.members.map((m) => m.id));
    expect(new Set(drawn)).toEqual(new Set(graph.edges.filter((e) => e.id !== "b1-b2-data").map((e) => e.id)));
    expect(drawn).toHaveLength(new Set(drawn).size);
  });

  it("keeps the recorded edge's ID when a line stands for exactly one edge", () => {
    const ids = visibleGraph(graph, new Set(["root"])).edges.map((e) => e.id);
    expect(ids[0]).toBe("in-a1-data");
    expect(ids[1]).toMatch(/^group:/);
  });
});

describe("initialExpansion", () => {
  it("opens small graphs fully", () => {
    expect(initialExpansion(graph)).toEqual(expandableIds(graph));
  });

  it("opens containers but leaves blocks closed in larger graphs", () => {
    const many = Array.from({ length: 40 }, (_, i) => node(`a-extra${i}`, "a"));
    expect(initialExpansion({ ...graph, nodes: [...graph.nodes, ...many] })).toEqual(new Set(["root"]));
  });
});

it("finds ancestors nearest first", () => {
  expect(ancestors(graph, "a1")).toEqual(["a", "root"]);
  expect(ancestors(graph, "in")).toEqual([]);
});

it("names bare indexes after their container", () => {
  expect(displayName({ name: "0", qualified_path: "model.blocks.0" })).toBe("blocks.0");
  expect(displayName({ name: "attn", qualified_path: "blocks.0.attn" })).toBe("attn");
});

import type { ArchitectureGraph } from "@neural-observatory/frontend-types";
import { partialGraph } from "../../test/fixtures";
import { childrenByParent, evidenceKinds, formatShape, formatTensor, graphLimitations, limitationsFor, normalizeGraph } from "./graph";

const minimal: ArchitectureGraph = { id: "g", project_id: "p", model_id: "m", framework: "pytorch", level: "model" };

describe("normalizeGraph", () => {
  it("fills only the schema defaults and never assumes completeness", () => {
    const g = normalizeGraph(minimal);
    expect(g.nodes).toEqual([]);
    expect(g.edges).toEqual([]);
    expect(g.limitations).toEqual([]);
    expect(g.metadata).toEqual({});
    expect(g.is_complete).toBe(false);
    expect(g.framework_version).toBeUndefined();
  });

  it("defaults node and edge collections and edge_type", () => {
    const g = normalizeGraph({
      ...minimal,
      nodes: [
        { id: "a", id_stable: true, kind: "module", name: "a", operation: "x", category: "Linear", provenance: [{ kind: "inferred", method: "m", adapter: "t", adapter_version: "1", captured_at: "2026-12-07T00:00:00Z" }] },
      ],
      edges: [{ id: "e", source: "a", target: "a", provenance: [{ kind: "inferred", method: "m", adapter: "t", adapter_version: "1", captured_at: "2026-12-07T00:00:00Z" }] }],
    });
    expect(g.nodes[0]).toMatchObject({ inputs: [], outputs: [], parameters: [], attributes: {} });
    expect(g.edges[0]).toMatchObject({ edge_type: "data", attributes: {} });
  });
});

describe("formatting", () => {
  it("distinguishes unknown rank, unknown dimension and missing dtype", () => {
    expect(formatShape(null)).toBe("rank unknown");
    expect(formatShape(["batch", 3, null])).toBe("[batch, 3, ?]");
    expect(formatShape([])).toBe("[]");
    expect(formatTensor({ shape: [2] })).toBe("[2] dtype not recorded");
  });
});

describe("fixture helpers", () => {
  it("splits limitations by target", () => {
    const g = partialGraph();
    expect(graphLimitations(g).map((l) => l.code)).toEqual(["dynamic_control_flow"]);
    const head = g.nodes.find((n) => n.name === "lm_head")!;
    expect(limitationsFor(g, "node", head.id).map((l) => l.code)).toEqual(["missing_shape"]);
  });

  it("groups children under their parent and lists evidence kinds once", () => {
    const g = partialGraph();
    const byParent = childrenByParent(g.nodes);
    expect(byParent.get(null)?.map((n) => n.name)).toEqual(["TinyLM"]);
    const embed = g.nodes.find((n) => n.name === "embed")!;
    expect(evidenceKinds(embed)).toEqual(["structural", "static"]);
  });
});

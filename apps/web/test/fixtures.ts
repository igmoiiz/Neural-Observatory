import type { ArchitectureGraph } from "@neural-observatory/frontend-types";
import { normalizeGraph } from "@/lib/graph";
import complete from "./fixtures/schema-test-complete-graph.json";
import partial from "./fixtures/schema-test-partial-graph.json";

// Schema test data written by e2e/fixture_api.py (validated by Pydantic there);
// not golden graphs.
export const partialGraph = () => normalizeGraph(partial as unknown as ArchitectureGraph);
export const completeGraph = () => normalizeGraph(complete as unknown as ArchitectureGraph);

export function nodeByName(graph: ReturnType<typeof partialGraph>, name: string) {
  const node = graph.nodes.find((n) => n.name === name);
  if (!node) throw new Error(`fixture has no node ${name}`);
  return node;
}

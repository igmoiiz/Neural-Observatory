import { partialGraph } from "../../test/fixtures";
import { LEAF_HEIGHT, LEAF_WIDTH, layoutGraph } from "./layout";

describe("layoutGraph (ELK)", () => {
  it("places every node, sizes leaves fixed and containers around their children", async () => {
    const g = partialGraph();
    const result = await layoutGraph(g);
    expect(result.engine).toBe("elk");
    expect(result.boxes.size).toBe(g.nodes.length);

    const parents = new Set(g.nodes.map((n) => n.parent_id).filter(Boolean));
    for (const node of g.nodes) {
      const box = result.boxes.get(node.id)!;
      if (!parents.has(node.id)) {
        expect(box).toMatchObject({ width: LEAF_WIDTH, height: LEAF_HEIGHT });
      }
      if (node.parent_id) {
        // Child positions are relative to the parent and must fit inside it.
        const parent = result.boxes.get(node.parent_id)!;
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.y).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(parent.width);
        expect(box.y + box.height).toBeLessThanOrEqual(parent.height);
      }
    }
  });
});

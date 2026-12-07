import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { nodeByName, partialGraph } from "../../../test/fixtures";
import { Inspector, type Selection } from "./Inspector";

describe("Inspector", () => {
  it("prompts for a selection when nothing is selected", () => {
    render(<Inspector graph={partialGraph()} selection={null} onSelect={() => {}} />);
    expect(screen.getByText(/Select a node or edge/)).toBeInTheDocument();
  });

  it("shows shapes, parameters, attributes and every provenance record", () => {
    const g = partialGraph();
    const embed = nodeByName(g, "embed");
    render(<Inspector graph={g} selection={{ kind: "node", id: embed.id }} onSelect={() => {}} />);
    expect(screen.getByRole("heading", { name: "embed" })).toBeInTheDocument();
    expect(screen.getByText("1,600")).toBeInTheDocument();
    expect(screen.getByText("num_embeddings")).toBeInTheDocument();
    const records = within(screen.getByRole("list", { name: "Provenance records" })).getAllByRole("listitem");
    expect(records).toHaveLength(2);
    expect(within(records[0]!).getByText("Structural")).toBeInTheDocument();
    expect(within(records[1]!).getByText("tiny_lm/model.py:12–40")).toBeInTheDocument();
  });

  it("marks unknown rank, unknown dims and missing values instead of inventing them", () => {
    const g = partialGraph();
    const head = nodeByName(g, "lm_head");
    render(<Inspector graph={g} selection={{ kind: "node", id: head.id }} onSelect={() => {}} />);
    expect(screen.getByText("rank unknown")).toBeInTheDocument();
    expect(screen.getByTitle("unknown dimension")).toHaveTextContent("?");
    expect(screen.getByText(/missing_shape/)).toBeInTheDocument();
    expect(screen.getAllByText("not recorded").length).toBeGreaterThan(0);
    expect(screen.getAllByText("none recorded")).toHaveLength(2); // parameters, attributes
  });

  it("shows edge limitations and links to endpoint nodes", async () => {
    const g = partialGraph();
    const residual = g.edges.find((e) => e.edge_type === "residual")!;
    const onSelect = vi.fn<(s: Selection) => void>();
    render(<Inspector graph={g} selection={{ kind: "edge", id: residual.id }} onSelect={onSelect} />);
    expect(screen.getByRole("heading", { name: "embed → add" })).toBeInTheDocument();
    expect(screen.getByText(/missing_source_mapping/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "embed" }));
    expect(onSelect).toHaveBeenCalledWith({ kind: "node", id: residual.source });
  });
});

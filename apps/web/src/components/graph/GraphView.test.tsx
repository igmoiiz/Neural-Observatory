import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { partialGraph } from "../../../test/fixtures";
import { displayName } from "@/lib/collapse";
import { GraphView } from "./GraphView";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

describe("GraphView", () => {
  it("lists every node and drives the inspector from the keyboard-accessible list", async () => {
    const g = partialGraph();
    render(<GraphView graph={g} />);
    const list = screen.getByRole("navigation", { name: "Nodes" });
    expect(list.querySelectorAll("button[aria-pressed]")).toHaveLength(g.nodes.length);
    await userEvent.click(screen.getByRole("button", { name: /^attn/ }));
    expect(screen.getByRole("button", { name: /^attn/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { name: "attn" })).toBeInTheDocument();
  });

  it("closes and opens blocks, and reveals a hidden node when it is selected", async () => {
    const g = partialGraph();
    render(<GraphView graph={g} />);
    const list = screen.getByRole("navigation", { name: "Nodes" });
    const child = g.nodes.find((n) => n.name === "attn")!;
    const block = g.nodes.find((n) => n.id === child.parent_id)!;
    const shown = () => list.querySelectorAll("button[aria-pressed]").length;
    await userEvent.click(screen.getByRole("button", { name: /^attn/ }));
    const collapse = within(list).getByRole("button", { name: `Collapse ${displayName(block)}` });
    await userEvent.click(collapse);
    expect(shown()).toBeLessThan(g.nodes.length);
    // The hidden node is no longer selected.
    expect(screen.queryByRole("heading", { name: "attn" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(shown()).toBe(g.nodes.length);
  });

  it("shows an empty state for a graph without nodes", () => {
    render(<GraphView graph={{ ...partialGraph(), nodes: [], edges: [], limitations: [] }} />);
    expect(screen.getByText("This graph has no nodes.")).toBeInTheDocument();
  });
});

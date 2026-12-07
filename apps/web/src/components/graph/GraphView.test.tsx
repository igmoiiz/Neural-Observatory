import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { partialGraph } from "../../../test/fixtures";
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
    expect(list.querySelectorAll("button")).toHaveLength(g.nodes.length);
    await userEvent.click(screen.getByRole("button", { name: /^attn/ }));
    expect(screen.getByRole("button", { name: /^attn/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { name: "attn" })).toBeInTheDocument();
  });

  it("shows an empty state for a graph without nodes", () => {
    render(<GraphView graph={{ ...partialGraph(), nodes: [], edges: [], limitations: [] }} />);
    expect(screen.getByText("This graph has no nodes.")).toBeInTheDocument();
  });
});

import { render, screen } from "@testing-library/react";
import { completeGraph, partialGraph } from "../../../test/fixtures";
import { IncompleteBanner } from "./IncompleteBanner";

describe("IncompleteBanner", () => {
  it("is shown for an incomplete graph with graph-level limitations and counts", () => {
    render(<IncompleteBanner graph={partialGraph()} />);
    expect(screen.getByRole("heading", { name: /Incomplete capture/ })).toBeInTheDocument();
    expect(screen.getByText("dynamic_control_flow")).toBeInTheDocument();
    expect(screen.getByText(/1 node-level and 1 edge-level/)).toBeInTheDocument();
  });

  it("is shown when completeness is not asserted even without limitations", () => {
    render(<IncompleteBanner graph={{ ...completeGraph(), is_complete: false }} />);
    expect(screen.getByText("No graph-level limitation was recorded.")).toBeInTheDocument();
  });

  it("is hidden only when the producer asserts completeness", () => {
    const { container } = render(<IncompleteBanner graph={completeGraph()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

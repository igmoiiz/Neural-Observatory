import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiRequestError } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "./states";

describe("state views", () => {
  it("announces loading politely", () => {
    render(<LoadingState label="Loading graph…" />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading graph…");
  });

  it("shows API error code and request id, and retries", async () => {
    const retry = vi.fn();
    render(<ErrorState title="Could not load graph" error={new ApiRequestError(404, "graph_not_found", "nope", "req-1")} onRetry={retry} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("graph_not_found");
    expect(alert).toHaveTextContent("request req-1");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("renders an empty state", () => {
    render(<EmptyState title="No projects yet." />);
    expect(screen.getByText("No projects yet.")).toBeInTheDocument();
  });
});

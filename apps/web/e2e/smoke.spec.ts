import { expect, test, type Page } from "@playwright/test";

// Runs against the real API serving schema-test graphs (e2e/fixture_api.py).
// They are schema test data, not golden graphs.

// Any uncaught page error (e.g. a React update loop) fails the test.
let pageErrors: string[] = [];
test.beforeEach(({ page }) => {
  pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));
});
test.afterEach(() => {
  expect(pageErrors).toEqual([]);
});

async function openGraph(page: Page, modelId: string) {
  await page.goto("/");
  await page.getByRole("link", { name: /Schema test project/ }).click();
  await page.getByRole("link", { name: new RegExp(modelId) }).click();
  await expect(page.getByTestId("graph-canvas")).toHaveAttribute("data-layout-state", "ready", { timeout: 15_000 });
}

test("projects list and empty project state", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Schema test project/ })).toBeVisible();
  await page.getByRole("link", { name: /Empty project/ }).click();
  await expect(page.getByText("No graphs stored for this project.")).toBeVisible();
});

test("partial graph renders every node with evidence and the incomplete banner", async ({ page }) => {
  await openGraph(page, "schema-test-tiny-lm");
  const canvas = page.getByTestId("graph-canvas");
  await expect(page.getByTestId("graph-counts")).toHaveText("13 nodes · 11 edges");
  await expect(canvas.getByTestId("no-node")).toHaveCount(13);
  await expect(canvas.locator(".react-flow__edge")).toHaveCount(11);
  for (const node of await canvas.getByTestId("no-node").all()) {
    await expect(node.locator("[data-evidence]").first()).toBeVisible();
  }
  const banner = page.getByTestId("incomplete-banner");
  await expect(banner).toContainText("Incomplete capture");
  await expect(banner).toContainText("dynamic_control_flow");
});

test("keyboard: focus a node, select it, read the inspector", async ({ page }) => {
  await openGraph(page, "schema-test-tiny-lm");
  const head = page.getByRole("group", { name: /^lm_head, Linear/ });
  await head.focus();
  await page.keyboard.press("Enter");
  const inspector = page.getByTestId("inspector");
  await expect(inspector.getByRole("heading", { name: "lm_head" })).toBeVisible();
  await expect(inspector).toContainText("rank unknown");
  await expect(inspector.locator("abbr[title='unknown dimension']")).toHaveCount(1);
  await expect(inspector).toContainText("missing_shape");
  await expect(inspector.getByRole("list", { name: "Provenance records" }).getByRole("listitem")).toHaveCount(1);

  // Switching selection from the node list after a canvas selection
  // (regression: this used to trigger a React update loop).
  await page.getByRole("navigation", { name: "Nodes" }).getByRole("button", { name: /^embed/ }).press("Enter");
  await expect(inspector.getByRole("heading", { name: "embed" })).toBeVisible();
  await expect(inspector.getByRole("list", { name: "Provenance records" }).getByRole("listitem")).toHaveCount(2);
  await expect(inspector).toContainText("tiny_lm/model.py:12–40");
  await expect(inspector).toContainText("1,600");
  await expect(page.getByRole("group", { name: /^embed, Embedding/ })).toHaveClass(/selected/);
  await expect(head).not.toHaveClass(/selected/);
});

test("keyboard: select an edge and see its limitation", async ({ page }) => {
  await openGraph(page, "schema-test-tiny-lm");
  const edge = page.getByRole("group", { name: /^residual edge from embed to add/ }).or(
    page.locator('.react-flow__edge[aria-label^="residual edge from embed to add"]'),
  );
  await edge.first().focus();
  await page.keyboard.press("Enter");
  const inspector = page.getByTestId("inspector");
  await expect(inspector.getByRole("heading", { name: "embed → add" })).toBeVisible();
  await expect(inspector).toContainText("missing_source_mapping");
});

test("complete graph shows no incomplete banner", async ({ page }) => {
  await openGraph(page, "schema-test-mlp");
  await expect(page.getByTestId("graph-counts")).toHaveText("3 nodes · 2 edges");
  await expect(page.getByTestId("incomplete-banner")).toHaveCount(0);
  await expect(page.getByText("producer asserts complete capture")).toBeVisible();
});

test("unknown graph shows the API error", async ({ page }) => {
  await page.goto("/graphs/does-not-exist");
  const alert = page.getByRole("alert").filter({ hasText: "Could not load graph" });
  await expect(alert).toContainText("Could not load graph");
  await expect(alert).toContainText("graph_not_found");
});

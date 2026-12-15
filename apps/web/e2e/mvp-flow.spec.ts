import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type Page } from "@playwright/test";

// The whole MVP flow in the browser, with a real run of a real (fixture) model:
// add -> scan -> review -> approve -> run -> graph -> source.
// The interpreter is this repository's own environment, which needs the torch
// dependency group: uv sync --group torch.
const repoRoot = resolve(__dirname, "../../..");
const models = resolve(repoRoot, "tests/fixtures/pytorch_models");
const python = resolve(repoRoot, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

test.describe.configure({ mode: "serial", timeout: 120_000 });

async function openForm(page: Page, model: string) {
  await page.goto("/");
  await page.getByRole("link", { name: /^Golden models/ }).click();
  await page.getByRole("button", { name: `Inspect ${model}`, exact: true }).click();
  await page.getByLabel("Python environment").selectOption("__other__");
  await page.getByLabel("Full path to python").fill(python);
}

test("add a folder and scan it without running code", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Folder (full path)").fill(models);
  await page.getByLabel("Name").fill("Golden models");
  await page.getByRole("button", { name: "Add project" }).click();
  await expect(page.getByRole("heading", { name: "Golden models" })).toBeVisible();
  await page.getByRole("button", { name: "Scan project" }).click();
  const found = page.getByRole("list", { name: "Models found" });
  await expect(found.getByText("TinyLM", { exact: true })).toBeVisible();
  await expect(found.getByRole("listitem").filter({ hasText: "CausalAttention" })).toContainText("used inside another model");
});

test("review, approve, run, then read the graph and its source", async ({ page }) => {
  expect(existsSync(python)).toBe(true);
  await openForm(page, "TinyLM");
  await page.getByLabel("Take arguments from a config file").selectOption("config.yaml");
  await page.getByLabel("Section in that file").fill("model");
  await page.getByLabel("Example input shape").fill("1, 4");
  await page.getByRole("button", { name: "Review what will run" }).click();

  const review = page.getByTestId("approval-review");
  await expect(review).toContainText("IMPORT AND RUN PROJECT CODE");
  await expect(review).toContainText('"d_model": 16');
  await expect(review.getByRole("list", { name: "Warnings" })).toContainText("executes the project's own code");

  // Editing anything withdraws the review, so stale details cannot be approved.
  await page.getByLabel("Example input shape").fill("1, 6");
  await expect(review).toHaveCount(0);
  await page.getByRole("button", { name: "Review what will run" }).click();
  await review.getByRole("button", { name: "Approve and run this code" }).click();
  await page.getByRole("link", { name: "Open the graph" }).click({ timeout: 90_000 });

  // 71 nodes: opens as an outline with both blocks closed.
  const canvas = page.getByTestId("graph-canvas");
  await expect(canvas).toHaveAttribute("data-layout-state", "ready", { timeout: 15_000 });
  await expect(page.getByTestId("graph-counts")).toHaveText("71 nodes · 70 edges");
  await expect(page.getByText("7,072 parameters")).toBeVisible();
  await expect(page.getByTestId("visible-count")).toHaveText("Showing 11 of 71 nodes");
  await expect(canvas.getByTestId("no-node")).toHaveCount(11);

  // Open a block, then its attention, from the keyboard-accessible list.
  const list = page.getByRole("navigation", { name: "Nodes" });
  await list.getByRole("button", { name: /^Expand blocks\.0,/ }).press("Enter");
  await list.getByRole("button", { name: /^Expand attn,/ }).press("Enter");
  await expect(canvas.locator('[data-category="Activation"]').first()).toBeVisible();

  // Source of the attention class, highlighted, straight from its provenance.
  await list.getByRole("button", { name: /^attn Attention/ }).click();
  const inspector = page.getByTestId("inspector");
  await inspector.getByRole("button", { name: "View source" }).first().click();
  const source = inspector.getByTestId("source-code");
  await expect(source.locator("[data-marked]").first()).toContainText("class CausalAttention");

  // Closing the block deselects what it hides and removes it from the canvas.
  await list.getByRole("button", { name: "Collapse blocks.0" }).press("Enter");
  await expect(canvas.getByTestId("no-node")).toHaveCount(11);
  await expect(inspector).toContainText("Select a node or edge");
});

test("a model that cannot be built reports why", async ({ page }) => {
  await openForm(page, "BrokenInit");
  await page.getByRole("button", { name: "Review what will run" }).click();
  await page.getByRole("button", { name: "Approve and run this code" }).click();
  const failure = page.getByRole("alert").filter({ hasText: "The run failed." });
  await expect(failure).toContainText("cannot build this model", { timeout: 90_000 });
  await expect(failure).toContainText("construction_failed");
});

test("missing arguments are refused before anything runs", async ({ page }) => {
  await openForm(page, "TinyLM");
  await page.getByLabel("Constructor arguments (JSON)").fill('{"config": {"$config": {"file": "../secrets.yaml"}}}');
  await page.getByRole("button", { name: "Review what will run" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "This cannot be run" })).toContainText("invalid_config_file");
  await expect(page.getByRole("button", { name: "Approve and run this code" })).toHaveCount(0);
});

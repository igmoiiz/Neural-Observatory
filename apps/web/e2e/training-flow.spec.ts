import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

// Train-and-observe in the browser with a real fixture training script, then the
// same run's activations on the graph of the exact model it trained.
const repoRoot = resolve(__dirname, "../../..");
const folder = resolve(repoRoot, "tests/fixtures/training");
const python = resolve(repoRoot, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

test.describe.configure({ mode: "serial", timeout: 150_000 });

test("train, watch metrics live, and see activations on the matching graph", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Folder (full path)").fill(folder);
  await page.getByLabel("Name").fill("Training fixture");
  await page.getByRole("button", { name: "Add project" }).click();
  await page.getByRole("button", { name: "Scan project" }).click();
  await expect(page.getByRole("list", { name: "Models found" })).toContainText("Net");

  // A graph of the model the script trains, for the overlay later.
  const models = page.getByRole("list", { name: "Models found" });
  await models.getByRole("button", { name: "Inspect Net", exact: true }).click();
  await models.getByLabel("Python environment").selectOption("__other__");
  await models.getByLabel("Full path to python").fill(python);
  await models.getByRole("button", { name: "Review what will run" }).click();
  await models.getByRole("button", { name: "Approve and run this code" }).click();
  await expect(models.getByRole("link", { name: "Open the graph" })).toBeVisible({ timeout: 90_000 });
  await models.getByRole("button", { name: "Close" }).click();

  const train = page.getByTestId("train-section");
  await train.locator("summary").click();
  await train.getByLabel("Python environment").selectOption("__other__");
  await train.getByLabel("Full path to python").fill(python);
  await train.getByLabel("Arguments for the script").fill("--steps 40 --sleep 0.15");
  await expect(train).toContainText("Passed as 4 separate arguments");
  await train.getByLabel("Stop after optimizer steps").fill("12");
  await train.getByLabel("Activation snapshot every N steps").fill("4");
  await train.getByRole("button", { name: "Review what will run" }).click();
  const review = train.getByTestId("approval-review");
  await expect(review).toContainText("RUN THE PROJECT'S TRAINING SCRIPT");
  await expect(review).toContainText("train_tiny.py");
  await review.getByRole("button", { name: "Approve and run this code" }).click();

  // The run page updates while the script is still running.
  await expect(page.getByTestId("run-status")).toHaveText("Running", { timeout: 60_000 });
  await expect(page.getByTestId("chart-backward_value")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("run-status")).toHaveText("Finished", { timeout: 90_000 });
  await expect(page.getByTestId("chart-backward_value")).toContainText("step 12:");
  await expect(page.getByText("12 (stopped at the limit)")).toBeVisible();
  await expect(page.getByRole("table", { name: "Latest activation summaries" })).toContainText("body.0");
  await expect(page.getByTestId("run-output")).toContainText("step 11 loss");

  await page.getByRole("link", { name: /train_tiny\.py:Net/ }).click();
  await expect(page.getByTestId("overlay-banner")).toContainText("Showing the latest activation summaries", { timeout: 15_000 });
  const list = page.getByRole("navigation", { name: "Nodes" });
  await list.getByRole("button", { name: /^head Linear/ }).click();
  await expect(page.getByRole("region", { name: "Runtime activation" }).or(page.getByLabel("Runtime activation"))).toContainText("[8, 1]");
});

test("generate and observe: calls, KV cache growth, top tokens and an attention heatmap", async ({ page }) => {
  const generation = resolve(repoRoot, "tests/fixtures/generation");
  await page.goto("/");
  await page.getByLabel("Folder (full path)").fill(generation);
  await page.getByLabel("Name").fill("Generation fixture");
  await page.getByRole("button", { name: "Add project" }).click();
  await page.getByRole("button", { name: "Scan project" }).click();
  const section = page.getByTestId("generate-section");
  await section.locator("summary").click();
  await section.getByLabel("Python environment").selectOption("__other__");
  await section.getByLabel("Full path to python").fill(python);
  await section.getByLabel("Arguments for the script").fill("--tokens 4");
  await section.getByRole("button", { name: "Review what will run" }).click();
  await expect(section.getByTestId("approval-review")).toContainText("RUN THE PROJECT'S GENERATION SCRIPT");
  await section.getByRole("button", { name: "Approve and run this code" }).click();

  await expect(page.getByTestId("run-status")).toHaveText("Finished", { timeout: 90_000 });
  const calls = page.getByRole("table", { name: "Model calls" });
  await expect(calls.locator("tbody tr")).toHaveCount(4);
  await expect(calls.locator("tbody tr").first()).toContainText("3 tokens");
  await expect(calls.locator("tbody tr").nth(1)).toContainText("1 tokens");
  await expect(page.getByTestId("cache-chart")).toBeVisible();
  await expect(page.getByRole("list", { name: "Top next tokens" }).getByRole("listitem")).toHaveCount(10);

  const heatmap = page.getByTestId("attention-heatmap");
  await expect(heatmap.getByRole("img")).toHaveAttribute("aria-label", /3 query by 3 key positions/);
  await calls.getByRole("button", { name: "2", exact: true }).click();
  await expect(heatmap.getByRole("img")).toHaveAttribute("aria-label", /1 query by 4 key positions/);
  await heatmap.getByRole("button", { name: "Show as table" }).click();
  // Positions are labelled with the token ids reconstructed from the calls.
  await expect(heatmap.getByRole("table").locator("thead")).toHaveText(/#1\s*#2\s*#3\s*#\d+/);
});

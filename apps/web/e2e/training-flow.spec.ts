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
  await expect(page.getByText("12 (stopped at the step limit)")).toBeVisible();
  await expect(page.getByRole("table", { name: "Latest activation summaries" })).toContainText("body.0");
  await expect(page.getByTestId("run-output")).toContainText("step 11 loss");

  await page.getByRole("link", { name: /train_tiny\.py:Net/ }).click();
  await expect(page.getByTestId("overlay-banner")).toContainText("Showing the latest activation summaries", { timeout: 15_000 });
  const list = page.getByRole("navigation", { name: "Nodes" });
  await list.getByRole("button", { name: /^head Linear/ }).click();
  await expect(page.getByRole("region", { name: "Runtime activation" }).or(page.getByLabel("Runtime activation"))).toContainText("[8, 1]");
});

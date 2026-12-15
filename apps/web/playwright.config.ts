import { defineConfig, devices } from "@playwright/test";

// The smoke test runs the real API (services/api) on a throwaway SQLite DB
// filled with schema-test graphs by e2e/fixture_api.py, and a production build
// of the web app whose /api/v1 rewrite points at it. Ports differ from the
// defaults (8765 / 3000) so a developer's running instances are never reused.
const API_PORT = 8799;
const WEB_PORT = 3100;
const repoRoot = "../..";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  // One server allows one run at a time, so test files that start runs cannot overlap.
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  timeout: 30_000,
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: "uv run python apps/web/e2e/fixture_api.py serve",
      cwd: repoRoot,
      env: { NEURAL_OBSERVATORY_PORT: String(API_PORT) },
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "pipe",
    },
    {
      command: `npx next build && npx next start --hostname 127.0.0.1 --port ${WEB_PORT}`,
      env: {
        NEURAL_OBSERVATORY_API_ORIGIN: `http://127.0.0.1:${API_PORT}`,
        NEURAL_OBSERVATORY_WEB_DIST_DIR: ".next-e2e",
      },
      url: `http://127.0.0.1:${WEB_PORT}/`,
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});

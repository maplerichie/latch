import { defineConfig } from "@playwright/test";

const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL;

export default defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: externalBaseURL || "http://localhost:3001",
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: externalBaseURL ? undefined : [
    {
      command: "PYTHONPATH=../api:../worker ../../.venv/bin/python ../api/tests/browser_server.py",
      url: "http://127.0.0.1:8011/api/health/ready",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: "PUBLIC_ORIGIN=http://localhost:3001 API_INTERNAL_URL=http://127.0.0.1:8011 npm run dev -- -p 3001",
      url: "http://127.0.0.1:3001",
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});

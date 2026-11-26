import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 45000,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:5183",
    launchOptions: {
      executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined,
    },
  },
  webServer: [
    {
      command: `"${process.env.BILIKI_TEST_PYTHON || "python"}" ../backend/tests/ui_server.py`,
      url: "http://127.0.0.1:8103/api/health",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5183",
      env: { BILIKI_API_TARGET: "http://127.0.0.1:8103" },
      url: "http://127.0.0.1:5183",
      reuseExistingServer: false,
    },
  ],
});

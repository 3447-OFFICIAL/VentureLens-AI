import { defineConfig, devices } from "@playwright/test";

// Starts the real API on a throwaway SQLite database, then the built frontend.
export default defineConfig({
  testDir: "./tests/e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:3100", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "rm -f e2e.db && python -m uvicorn main:app --port 8100",
      cwd: "../backend",
      url: "http://127.0.0.1:8100/api/ready",
      env: { DATABASE_URL: "sqlite+aiosqlite:///./e2e.db", STORAGE_DIR: "storage/e2e", ANTHROPIC_API_KEY: "", TRUST_PROXY: "true" },
      reuseExistingServer: false,
    },
    {
      command: "npx next start -p 3100",
      url: "http://127.0.0.1:3100",
      env: { API_INTERNAL_URL: "http://127.0.0.1:8100" },
      reuseExistingServer: false,
    },
  ],
});

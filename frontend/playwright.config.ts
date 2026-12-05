import { defineConfig } from "@playwright/test";

// E2E against a locally running stack (API on :8000 with FORGE_ENV=development, web on :3000
// with NEXT_PUBLIC_FORGE_AUTH_MODE=dev). Synthetic data only.
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: process.env.FORGE_WEB_URL ?? "http://127.0.0.1:3000",
    trace: "off",
    viewport: { width: 1280, height: 860 },
    deviceScaleFactor: 2,
  },
});

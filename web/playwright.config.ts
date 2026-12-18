import { defineConfig } from "@playwright/test";

const local = "http://127.0.0.1:4173";
export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL: local,
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
  },
  webServer: {
    command: "npm run preview",
    url: local,
    reuseExistingServer: false,
  },
});

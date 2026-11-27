import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: 1,
  use: { baseURL: "http://localhost:3100", viewport: { width: 1440, height: 900 } },
  webServer: {
    command: "NEXT_DIST_DIR=.next-e2e NEXT_PUBLIC_MOCK=1 npx next dev -p 3100",
    url: "http://localhost:3100",
    reuseExistingServer: true,
    timeout: 240_000,
  },
});

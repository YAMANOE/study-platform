import { defineConfig, devices } from "@playwright/test"

// The tests run the built site against tests/stub-api.mjs. To run them against
// a real backend: API_PROXY_TARGET=http://localhost:8000 bun run test
const STUB_PORT = 8099
const WEB_PORT = 4199
const realBackend = process.env.API_PROXY_TARGET

export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://localhost:${WEB_PORT}`,
    locale: "ar-JO",
    timezoneId: "Asia/Amman",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "phone",
      use: { viewport: { width: 390, height: 844 }, hasTouch: true },
    },
    { name: "desktop", use: { viewport: { width: 1280, height: 820 } } },
  ],
  webServer: [
    ...(realBackend
      ? []
      : [
          {
            command: "node tests/stub-api.mjs",
            env: { PORT: String(STUB_PORT) },
            port: STUB_PORT,
          },
        ]),
    {
      command: `node node_modules/vite/bin/vite.js build && node node_modules/vite/bin/vite.js preview --port ${WEB_PORT} --strictPort`,
      env: {
        API_PROXY_TARGET: realBackend ?? `http://127.0.0.1:${STUB_PORT}`,
      },
      port: WEB_PORT,
    },
  ],
})

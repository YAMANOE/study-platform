import { defineConfig, devices } from "@playwright/test"

// The tests run the built site against tests/stub-api.mjs. To run them against
// a real backend: API_PROXY_TARGET=http://localhost:8000 bun run test
const realBackend = process.env.API_PROXY_TARGET
// Two runs at once need ports, a build folder and a mode of their own.
const STUB_PORT = Number(process.env.STUB_PORT ?? 8099)
const WEB_PORT = Number(process.env.WEB_PORT ?? 4199)
const DIST = process.env.TEST_DIST ?? "dist"
const VITE = "node node_modules/vite/bin/vite.js"
const API = realBackend ?? `http://127.0.0.1:${STUB_PORT}`

/**
 * The site built and served. Vite runs one server for each mode of a project,
 * and in the mode `double` MathLab only shows its props.
 */
const site = (port: number, out: string, mode: string) => ({
  command: `${VITE} build --mode ${mode} --outDir ${out} && ${VITE} preview --mode ${mode} --port ${port} --strictPort --outDir ${out}`,
  env: { API_PROXY_TARGET: API },
  port,
})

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
    site(WEB_PORT, DIST, process.env.TEST_MODE ?? "production"),
    // Used by tests/book-mathlab.spec.ts.
    site(
      WEB_PORT + 1,
      `node_modules/.tmp/double${process.env.TEST_MODE ?? ""}`,
      `double${process.env.TEST_MODE ?? ""}`,
    ),
  ],
})

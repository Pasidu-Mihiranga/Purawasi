import { defineConfig, devices } from "@playwright/test";

/**
 * Viewport regression harness.
 *
 * The responsive defects this suite guards against were all invisible to
 * `tsc` and `vite build` — they only appear at a real viewport width. Without
 * an automated check they come straight back the next time a layout changes.
 *
 * The app is served as a static production build with no backend, so every
 * test must tolerate empty/failed API calls. That is deliberate: these assert
 * layout, not data.
 */
export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:4173",
    trace: "on-first-retry",
  },
  projects: [
    { name: "phone-small", use: { ...devices["Desktop Chrome"], viewport: { width: 360, height: 740 } } },
    { name: "phone", use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 } } },
    { name: "tablet", use: { ...devices["Desktop Chrome"], viewport: { width: 768, height: 1024 } } },
    { name: "laptop", use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 768 } } },
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
  ],
  webServer: {
    // Bind explicitly: the default preview host does not answer on 127.0.0.1
    // everywhere, which makes the readiness probe hang until it times out.
    command: "npx vite preview --port 4173 --strictPort --host 127.0.0.1",
    url: "http://127.0.0.1:4173",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});

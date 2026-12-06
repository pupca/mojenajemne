import { defineConfig, devices } from '@playwright/test'
import { BACKEND_DIR, BACKEND_URL, BASE_URL, PYTHON, backendEnv } from './e2e/env'

// Playwright starts its own stack (backend :8001 on the mojenajemne_e2e database, frontend :5174),
// so the dev servers and dev data stay untouched. Every worker seeds its own namespace of demo data
// (e2e/fixtures.ts), which lets tests run in parallel. See README, "E2E testy".
export default defineConfig({
  testDir: './e2e',
  // Coverage with COVERAGE=1 (#128, e2e/coverage.ts).
  globalSetup: './e2e/coverage-setup.ts',
  // Collecting coverage (COVERAGE=1, #128) slows every page load.
  timeout: process.env.COVERAGE ? 60_000 : 30_000,
  // Four workers against the Vite dev server load ~100 unbundled modules per navigation; under that
  // load the page can stop rendering for a few seconds after a reload (#116), longer than the default 5 s.
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  use: {
    baseURL: BASE_URL,
    trace: 'off',
    // Optional: reuse a preinstalled Chromium instead of `npx playwright install`.
    launchOptions: { executablePath: process.env.PW_CHROMIUM_PATH || undefined },
  },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
    { name: 'mobile', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' } },
  ],
  webServer: [
    {
      // A fresh copy of the migrated template database for every run (manage.py e2e_db).
      command: `"${PYTHON}" manage.py e2e_db && exec "${PYTHON}" manage.py runserver 127.0.0.1:8001 --noreload --skip-checks`,
      cwd: BACKEND_DIR,
      env: backendEnv as Record<string, string>,
      url: `${BACKEND_URL}/api/auth/csrf/`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npx vite --port 5174 --strictPort',
      env: { ...(process.env as Record<string, string>), BACKEND_URL, VITE_CACHE_DIR: 'node_modules/.vite-e2e' },
      url: BASE_URL,
      reuseExistingServer: false,
    },
  ],
})

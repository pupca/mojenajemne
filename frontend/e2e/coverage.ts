/* Frontend coverage from the e2e suite (#128): `COVERAGE=1 npx playwright test`.
 * Chromium's V8 coverage of every test page is mapped through Vite's source maps back to `src/`;
 * the report is printed at the end and written to coverage/e2e/ (HTML and lcov). */
import type { CoverageReportOptions } from 'monocart-coverage-reports'

export const COVERAGE = !!process.env.COVERAGE
/** A module of the app served by Vite, e.g. http://localhost:5174/src/App.tsx. */
export const APP_MODULE = /^https?:\/\/[^/]+\/src\//

export const coverageOptions: CoverageReportOptions = {
  name: 'Pokrytí frontendu z e2e testů',
  outputDir: './coverage/e2e',
  // Only the app's own modules served by Vite, not dependencies or Vite's client.
  entryFilter: (entry) => APP_MODULE.test(entry.url),
  // Vite's dev source maps name only the file; its module (localhost-5174/src/…) has the path.
  sourcePath: (filePath, info) => ((info.distFile as string | undefined) ?? filePath).replace(/^localhost-\d+\//, ''),
  // Files no test loaded count as uncovered.
  all: './src',
  reports: [['console-summary'], ['console-details', { skipPercent: 100 }], ['v8'], ['lcovonly'], ['markdown-summary']],
}

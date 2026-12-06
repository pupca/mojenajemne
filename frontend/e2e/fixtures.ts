/* Each worker gets its own demo data (seed_demo --namespace), so tests run in parallel. */
import { execFileSync } from 'node:child_process'
import AxeBuilder from '@axe-core/playwright'
import { test as base, expect, type Page, type TestInfo } from '@playwright/test'
import MCR from 'monocart-coverage-reports'
import { APP_MODULE, COVERAGE, coverageOptions } from './coverage'
import { BACKEND_DIR, DEMO_PASSWORD, PYTHON, backendEnv } from './env'

export type Demo = {
  /** e.g. `desktop-p0`: a worker runs tests of one project only, so projects never share data. */
  ns: string
  /** The namespaced address of a seeded account: tereza.mala@example.test → tereza.mala+NS@example.test. */
  email: (address: string) => string
  manager: string
  pilot: string
  other: string
  lease_2b: string
  property_2b: string
  property_3a: string
  tenant_jana: string
}

function seed(ns: string): Demo {
  // Idempotent: a worker restarted after a failure reuses its namespace.
  const out = execFileSync(PYTHON, ['manage.py', 'seed_demo', '--namespace', ns], {
    cwd: BACKEND_DIR,
    env: backendEnv,
    encoding: 'utf8',
  })
  const ids = JSON.parse(out.trim().split('\n').pop()!)
  const email = (address: string) => address.replace('@', `+${ns}@`)
  return { ns, email, manager: email('spravce@pilot.test'), ...ids }
}

export const test = base.extend<{ freshDemo: Demo; jsCoverage: void }, { demo: Demo }>({
  demo: [
    // Playwright requires the (empty) fixtures object pattern here.
    // eslint-disable-next-line no-empty-pattern
    async ({}, provide, workerInfo) => {
      await provide(seed(`${workerInfo.project.name}-p${workerInfo.parallelIndex}`))
    },
    { scope: 'worker' },
  ],
  /** Demo data for this test alone (about 2 s), for tests that change the seeded records. */
  freshDemo: async ({ demo }, provide, testInfo) => {
    await provide(seed(`${demo.ns}-${testInfo.testId.slice(0, 8)}-${testInfo.repeatEachIndex}-${testInfo.retry}`))
  },
  /** With COVERAGE=1, the test page's JS coverage goes to the e2e coverage report (e2e/coverage.ts). */
  jsCoverage: [
    async ({ page }, provide) => {
      if (!COVERAGE) return provide()
      const start = () => page.coverage.startJSCoverage({ resetOnNavigation: false })
      const save = async () => {
        // Only the app's modules (/src/): dependencies are most of the data and slow every save (#132).
        const entries = (await page.coverage.stopJSCoverage()).filter((e) => APP_MODULE.test(e.url))
        if (entries.length) await MCR(coverageOptions).add(entries)
      }
      // A full page load drops the previous document's counts in V8, so save them first.
      const { goto, reload } = page
      page.goto = async (...args) => (await save(), await start(), goto.apply(page, args))
      page.reload = async (...args) => (await save(), await start(), reload.apply(page, args))
      await start()
      await provide()
      await save()
    },
    { auto: true },
  ],
})

/** A name suffix unique within the worker's namespace, also across --repeat-each and retries. */
export function unique(testInfo: TestInfo) {
  const { project, repeatEachIndex, retry } = testInfo
  return repeatEachIndex || retry ? `${project.name} ${repeatEachIndex}.${retry}` : project.name
}

export { expect }

/** Signs in through the API (the login form itself is covered in overview.spec.ts) and opens `to`. */
export async function signIn(page: Page, email: string, to = '/prehled') {
  await page.request.get('/api/auth/csrf/')
  const csrf = (await page.context().cookies()).find((c) => c.name === 'csrftoken')?.value ?? ''
  const response = await page.request.post('/api/auth/login/', {
    data: { username: email, password: DEMO_PASSWORD },
    headers: { 'X-CSRFToken': csrf },
  })
  expect(response.ok(), await response.text()).toBe(true)
  await page.goto(to)
}

/** WCAG 2.2 AA check once animations have settled (axe would sample half-transparent text). */
export async function expectAccessible(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target).join(', ')})`)).toEqual([])
}

/** The organization menu is in the sidebar, which phones open first. */
export async function openOrganizationMenu(page: Page, testInfo: TestInfo) {
  if (testInfo.project.name === 'mobile')
    await page.getByRole('button', { name: 'Zobrazit nebo skrýt navigaci' }).click()
  await page
    .getByRole('button', { name: /Organizace/ })
    .first()
    .click()
}

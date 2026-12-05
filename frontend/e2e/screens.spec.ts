import AxeBuilder from '@axe-core/playwright'
import { type Page } from '@playwright/test'
import { expect, signIn, test } from './fixtures'

// Main screens with demo data: they load, are accessible, and screenshots for design review
// are saved in test-results/screens/.


async function check(page: Page, name: string, project: string) {
  // Sheets and dialogs slide in; axe would otherwise sample half-transparent text.
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(
    results.violations.map((v) => `${v.id}: ${v.help} @ ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`),
  ).toEqual([])
  await page.screenshot({ path: `test-results/screens/${project}-${name}.png`, fullPage: true })
}

test('návrhy obrazovek se vykreslí a jsou přístupné', async ({ page, demo }, testInfo) => {
  const project = testInfo.project.name
  await signIn(page, demo.manager)
  await expect(page.getByRole('table', { name: 'K vyřízení' })).toBeVisible()
  await check(page, '0-prehled', project)

  await page.goto('/nemovitosti')
  await expect(page.getByRole('heading', { name: 'Nemovitosti', level: 1 })).toBeVisible()
  await check(page, '1-nemovitosti', project)

  await page.goto(`/nemovitosti/${demo.property_2b}`)
  await expect(page.getByRole('heading', { name: 'Historie nájemníků' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Historie nájemníků' })).toContainText('Tomáš Beneš')
  await check(page, '1b-nemovitost', project)

  await page.goto(`/nemovitosti/${demo.property_3a}`)
  await expect(page.getByRole('heading', { name: 'Byt 3A', level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Fotky' }).getByRole('img')).toHaveCount(2)
  await check(page, '1c-volna-nemovitost', project)
  await page.getByRole('button', { name: 'Připravit inzerát' }).click()
  await expect(page.getByLabel('Text inzerátu')).toHaveValue(/Pronájem bytu 2\+kk/)
  await check(page, '1d-inzerat', project)

  await page.goto('/najemnici')
  await expect(page.getByRole('heading', { name: 'Nájemníci', level: 1 })).toBeVisible()
  await check(page, '2-najemnici', project)

  await page.goto(`/najemnici/${demo.tenant_jana}`)
  await expect(page.getByRole('heading', { name: 'Jana Nováková' })).toBeVisible()
  await check(page, '2b-najemnik', project)

  await page.goto(`/smlouvy/${demo.lease_2b}`)
  await expect(page.getByRole('heading', { name: 'Byt 2B' })).toBeVisible()
  await check(page, '2c-smlouva', project)

  await page.goto('/najemnici/novy')
  await expect(page.getByRole('heading', { name: 'Nový nájemník' })).toBeVisible()
  await check(page, '3-novy-najemnik', project)

  await page.goto('/navrhy/parovani') // The old draft URL leads to the real page.
  await expect(page.getByRole('heading', { name: 'Platby a banka', level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Adresa pro avíza' })).toContainText('@avize.localhost')
  await check(page, '5-platby', project)
})

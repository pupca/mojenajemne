import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// Runs last (alphabetical order, one worker), so the pilot lease already has charges and payments.
// Design drafts (/navrhy/…) render demo data; this checks they load, are accessible
// and saves screenshots for design review in test-results/screens/.

async function login(page: Page) {
  await page.goto('/')
  await page.getByLabel('E-mail').fill('spravce@pilot.test')
  await page.getByLabel('Heslo').fill('demo-heslo-2026')
  await page.getByRole('button', { name: 'Přihlásit se' }).click()
  await expect(page.getByRole('heading', { name: 'Nemovitosti', level: 1 })).toBeVisible()
}

async function check(page: Page, name: string, project: string) {
  // Sheets and dialogs slide in; axe would otherwise sample half-transparent text.
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help} @ ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([])
  await page.screenshot({ path: `test-results/screens/${project}-${name}.png`, fullPage: true })
}

test('návrhy obrazovek se vykreslí a jsou přístupné', async ({ page }, testInfo) => {
  const project = testInfo.project.name
  await login(page)
  await check(page, '1-nemovitosti', project)

  await page.goto('/nemovitosti/1')
  await expect(page.getByRole('heading', { name: 'Pod Dvorem 12' })).toBeVisible()
  await check(page, '1b-nemovitost', project)

  await page.goto('/jednotky/1')
  await expect(page.getByRole('heading', { name: 'Historie nájemníků' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Historie nájemníků' })).toContainText('Tomáš Beneš')
  await check(page, '1c-jednotka', project)

  await page.goto('/jednotky/3')
  await expect(page.getByRole('heading', { name: 'Byt 3A', level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Fotky' }).getByRole('img')).toHaveCount(2)
  await check(page, '1d-volna-jednotka', project)
  await page.getByRole('button', { name: 'Připravit inzerát' }).click()
  await expect(page.getByLabel('Text inzerátu')).toHaveValue(/Pronájem bytu 2\+kk/)
  await check(page, '1e-inzerat', project)

  await page.goto('/najemnici')
  await expect(page.getByRole('heading', { name: 'Nájemníci', level: 1 })).toBeVisible()
  await check(page, '2-najemnici', project)

  await page.goto('/najemnici/1')
  await expect(page.getByRole('heading', { name: 'Jana Nováková' })).toBeVisible()
  await check(page, '2b-najemnik', project)

  await page.goto('/smlouvy/1')
  await expect(page.getByRole('heading', { name: 'Byt 2B' })).toBeVisible()
  await check(page, '2c-smlouva', project)

  await page.goto('/najemnici/novy')
  await expect(page.getByRole('heading', { name: 'Nový nájemník' })).toBeVisible()
  await check(page, '3-novy-najemnik', project)

  await page.goto('/navrhy/prehled')
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()
  await expect(page.getByText('Návrh obrazovky.')).toBeVisible()
  await check(page, '4-prehled', project)

  await page.goto('/navrhy/parovani')
  await expect(page.getByRole('heading', { name: 'Párování plateb' })).toBeVisible()
  await check(page, '5-parovani', project)
  if (project === 'mobile') {
    await page.getByRole('button', { name: /MALA TEREZA/ }).click()
    await expect(page.getByRole('dialog')).toContainText('Návrh: Byt 3A')
    await check(page, '5b-parovani-detail', project)
  }

  await page.goto('/navrhy/portal')
  await expect(page.getByRole('heading', { name: /Byt 2B/ })).toBeVisible()
  await check(page, '6-portal-najemnika', project)
})

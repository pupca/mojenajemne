import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page) {
  await page.goto('/')
  await page.getByLabel('E-mail').fill('spravce@pilot.test')
  await page.getByLabel('Heslo').fill('demo-heslo-2026')
  await page.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()
}

test('pilot: předpis, částečná platba a zůstatek', async ({ page }, testInfo) => {
  await login(page)
  // Nájemníci → Jana Nováková → her lease.
  await page.goto('/najemnici')
  await page.getByRole('link', { name: 'Jana Nováková' }).click()
  await page.getByRole('link', { name: 'Smlouva a platby Byt 2B' }).click()
  await expect(page.getByRole('heading', { name: 'Byt 2B' })).toBeVisible()

  // Generating December again must not duplicate it (the project runs serially on one DB).
  await page.getByRole('button', { name: 'Vystavit předpis' }).click()
  await page.getByLabel('Měsíc').fill('2026-12')
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('prosinec 2026')

  if (testInfo.project.name === 'desktop') {
    await expect(page.getByText('28 000 Kč').first()).toBeVisible()
    await page.getByRole('button', { name: 'Zaznamenat platbu' }).click()
    await page.getByLabel('Datum přijetí').fill('2026-12-10')
    await page.getByLabel('Částka (Kč)').fill('20 000')
    await page.getByRole('button', { name: 'Uložit' }).click()
    await expect(page.getByRole('status')).toContainText('Platba 20 000 Kč je zaznamenaná')
  }
  await expect(page.getByText('Zbývá uhradit')).toBeVisible()
  await expect(page.locator('p.font-display').getByText('8 000 Kč')).toBeVisible()
  await expect(page.getByRole('img', { name: 'QR platba' })).toBeVisible()

  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([])
  await page.screenshot({ path: `test-results/lease-${testInfo.project.name}.png`, fullPage: true })
})

test('jiná organizace nevidí pilotní smlouvu', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('E-mail').fill('spravce@druha.test')
  await page.getByLabel('Heslo').fill('demo-heslo-2026')
  await page.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()
  await expect(page.getByText('Byt 2B')).toHaveCount(0)
  await page.goto('/smlouvy/1')
  await expect(page.getByRole('alert')).toContainText('nemáte přístup')
})

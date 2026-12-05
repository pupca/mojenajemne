import AxeBuilder from '@axe-core/playwright'
import { type Page } from '@playwright/test'
import { expect, signIn, test } from './fixtures'


// Changes Byt 2B's ledger, so it gets its own demo data (the expected balance stays exact).
test('pilot: předpis, částečná platba a zůstatek', async ({ page, freshDemo }, testInfo) => {
  await signIn(page, freshDemo.manager)
  // Nájemníci → Jana Nováková → her lease.
  await page.goto('/najemnici')
  await page.getByRole('link', { name: 'Jana Nováková' }).click()
  await page.getByRole('link', { name: 'Smlouva a platby Byt 2B' }).click()
  await expect(page.getByRole('heading', { name: 'Byt 2B' })).toBeVisible()

  await page.getByRole('button', { name: 'Vystavit předpis' }).click()
  await page.getByLabel('Měsíc').fill('2026-12')
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('prosinec 2026')

  await expect(page.getByText('28 000 Kč').first()).toBeVisible()
  await page.getByRole('button', { name: 'Zaznamenat platbu' }).click()
  await page.getByLabel('Datum přijetí').fill('2026-12-10')
  await page.getByLabel('Částka (Kč)').fill('20 000')
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('Platba 20 000 Kč je zaznamenaná')
  await expect(page.getByText('Zbývá uhradit')).toBeVisible()
  await expect(page.locator('p.font-display').getByText('8 000 Kč')).toBeVisible()
  await expect(page.getByRole('img', { name: 'QR platba' })).toBeVisible()

  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([])
  await page.screenshot({ path: `test-results/lease-${testInfo.project.name}.png`, fullPage: true })
})

test('jiná organizace nevidí pilotní smlouvu', async ({ page, demo }) => {
  await signIn(page, demo.email('spravce@druha.test'))
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()
  await expect(page.getByText('Byt 2B')).toHaveCount(0)
  await page.goto(`/smlouvy/${demo.lease_2b}`)
  await expect(page.getByRole('alert')).toContainText('nemáte přístup')
})

import AxeBuilder from '@axe-core/playwright'
import { expect, test } from './fixtures'

// Seed: Byt 1C has November partly paid (12 000 of 19 000 Kč), Garáž G4's lease ends 31. 1. 2027,
// Byt 3A and Stání G12 are vacant. Other specs in the worker's namespace may add leases and payments,
// so this one only reads. It also covers the login form; other specs sign in through the API.
test('přehled je úvodní obrazovka a ukazuje, co je potřeba vyřídit', async ({ page, demo }) => {
  await page.goto('/')
  await page.getByLabel('E-mail').fill(demo.manager)
  await page.getByLabel('Heslo').fill('demo-heslo-2026')
  await page.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()

  const worklist = page.getByRole('table', { name: 'K vyřízení' })
  const overdue = worklist.getByRole('row').filter({ hasText: 'Byt 1C' }).first()
  await expect(overdue).toContainText('Tereza Malá')
  await expect(overdue).toContainText('Po splatnosti')
  await expect(overdue).toContainText('7 000 Kč')
  // Overdue debts come first (the pilot spec may leave Byt 2B overdue too, with a larger debt).
  await expect(worklist.getByRole('row').nth(1)).toContainText('Po splatnosti')
  await expect(
    worklist.getByRole('row').filter({ hasText: 'Garáž G4' }).filter({ hasText: 'Smlouva končí 31. 1. 2027' }),
  ).toBeVisible()
  await expect(worklist.getByRole('row').filter({ hasText: 'Byt 3A' })).toContainText('Připravit inzerát')

  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([])

  // The month switch changes the numbers, not the worklist.
  const title = page.getByRole('group', { name: 'Měsíc' })
  const current = await title.textContent()
  await page.getByRole('button', { name: 'Předchozí měsíc' }).click()
  await expect(title).not.toHaveText(current ?? '')
  await expect(page.getByRole('button', { name: 'Tento měsíc' })).toBeVisible()
  await expect(worklist.getByRole('row').nth(1)).toContainText('Po splatnosti')

  // The action leads to the lease.
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).click()
  await expect(page.getByRole('heading', { name: 'Byt 1C', level: 1 })).toBeVisible()
})

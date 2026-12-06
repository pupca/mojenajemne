/* Administrace → smlouvy organizace (#121): edit, items and delete with history. */
import { expect, expectAccessible, signIn, test } from './fixtures'

test('administrace: smlouva – úprava, položky a smazání i s historií', async ({ page, freshDemo: demo }) => {
  await signIn(page, demo.email('platforma@example.test'), `/admin/organizace/${demo.pilot}`)
  const leases = page.getByRole('table', { name: 'Smlouvy organizace' })
  await expect(leases.getByRole('row')).toHaveCount(5) // Header and four leases.

  // The former tenant's ended lease: edit it.
  await leases.getByRole('row').filter({ hasText: 'Tomáš Beneš' }).getByRole('link').click()
  await expect(page.getByRole('heading', { level: 1, name: 'Byt 2B · Tomáš Beneš' })).toBeVisible()
  await page.getByLabel('Variabilní symbol').fill('12a')
  await page.getByRole('button', { name: 'Uložit smlouvu' }).click()
  await expect(page.getByText('Variabilní symbol může obsahovat jen číslice.')).toBeVisible()
  await page.getByLabel('Variabilní symbol').fill('2024009')
  await page.getByLabel('Konec').fill('2025-11-30')
  await page.getByRole('button', { name: 'Uložit smlouvu' }).click()
  await expect(page.getByText('Smlouva je uložená.')).toBeVisible()
  await expect(page.getByText('1. 3. 2024 – 30. 11. 2025')).toBeVisible()

  // Items: add, edit, delete.
  await page.getByRole('button', { name: 'Přidat položku' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel('Popis').fill('Parkování')
  await dialog.getByLabel('Částka (Kč)').fill('0')
  await dialog.getByRole('button', { name: 'Uložit položku' }).click()
  await expect(dialog.getByText('Zadejte kladnou částku v Kč, např. 25 000.')).toBeVisible()
  await dialog.getByLabel('Částka (Kč)').fill('1 500')
  await dialog.getByRole('button', { name: 'Uložit položku' }).click()
  await expect(page.getByText('Položka Parkování je přidaná.')).toBeVisible()
  const items = page.getByRole('table', { name: 'Položky smlouvy' })
  await expect(items).toContainText('1 500 Kč')
  await expectAccessible(page)

  await items.getByRole('button', { name: 'Upravit Parkování' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Částka (Kč)').fill('1 800')
  await dialog.getByRole('button', { name: 'Uložit položku' }).click()
  await expect(page.getByText('Položka Parkování je uložená.')).toBeVisible()
  await expect(items).toContainText('1 800 Kč')
  await items.getByRole('button', { name: 'Upravit Parkování' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat položku' }).click()
  await expect(page.getByText('Položka Parkování je smazaná.')).toBeVisible()
  await expect(items).not.toContainText('Parkování')

  // Jana's lease with charges and payments: the app would refuse to delete it.
  await page.goto(`/admin/organizace/${demo.pilot}/smlouvy/${demo.lease_2b}`)
  await expect(page.getByRole('heading', { level: 1, name: /^Byt 2B · Jana Nováková/ })).toBeVisible()
  await page.getByRole('button', { name: 'Smazat smlouvu' }).click()
  dialog = page.getByRole('dialog')
  await expect(dialog).toContainText(/\d+ předpis/)
  await expect(dialog).toContainText(/\d+ plat/)
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Smazat smlouvu i s historií' }).click()
  await expect(page).toHaveURL(new RegExp(`/admin/organizace/${demo.pilot}$`))
  await expect(page.getByText(/^Smlouva Byt 2B · Jana Nováková.* je smazaná\.$/)).toBeVisible()
  await expect(leases.getByRole('row')).toHaveCount(4)

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of ['Úprava smlouvy', 'Úprava položky smlouvy', 'Smazání smlouvy']) {
    await expect(audit.getByRole('row').filter({ hasText: action }).first()).toBeVisible()
  }
})

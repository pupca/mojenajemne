/* Vyúčtování (#130): file + result; a nedoplatek is a separate payment, a přeplatek goes back separately. */
import { expect, expectAccessible, signIn, test } from './fixtures'

const PDF = Buffer.from('%PDF-1.7\n% synthetic settlement\n%%EOF\n')

test('vyúčtování: nedoplatek k zaplacení zvlášť, přeplatek k vrácení, portál a e-mail', async ({
  page,
  browser,
  freshDemo,
}) => {
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  // The settlement lives on the lease; the menu has no Vyúčtování any more.
  await expect(page.getByRole('navigation').getByText('Vyúčtování')).toHaveCount(0)
  const panel = page.getByRole('region', { name: 'Vyúčtování' })
  await expect(panel).toContainText('Ke smlouvě zatím není žádné vyúčtování.')

  await panel.getByRole('button', { name: 'Přidat vyúčtování' }).click()
  await panel.getByRole('button', { name: 'Uložit a poslat nájemníkovi' }).click()
  await expect(panel.getByText('Vyberte soubor s vyúčtováním.')).toBeVisible()
  await panel.getByLabel('Soubor s vyúčtováním (PDF)').setInputFiles({
    name: 'vyuctovani-2025.pdf',
    mimeType: 'application/pdf',
    buffer: PDF,
  })
  await panel.getByLabel('Období').fill('2025')
  await expect(panel.getByLabel('Výsledek')).toHaveValue('debt')
  await panel.getByLabel('Částka (Kč)').fill('1 200')
  await panel.getByLabel('Splatnost nedoplatku').fill('2027-01-31')
  await expectAccessible(page)
  await panel.getByRole('button', { name: 'Uložit a poslat nájemníkovi' }).click()
  await expect(page.getByRole('status')).toContainText('nájemník dostal e-mail s nedoplatkem 1 200 Kč')
  const debt = panel.getByRole('listitem').filter({ hasText: 'Vyúčtování 2025' })
  await expect(debt).toContainText('Nedoplatek')
  await expect(debt).toContainText('splatnost 31. 1. 2027')
  // The file is a lease document (the charge is checked in the portal below).
  await expect(page.getByRole('region', { name: 'Dokumenty' })).toContainText('Vyúčtování 2025')

  // The same period again cannot add a second charge.
  await panel.getByRole('button', { name: 'Přidat vyúčtování' }).click()
  await panel.getByLabel('Soubor s vyúčtováním (PDF)').setInputFiles({
    name: 'znovu.pdf',
    mimeType: 'application/pdf',
    buffer: PDF,
  })
  await panel.getByLabel('Období').fill('2025')
  await panel.getByLabel('Částka (Kč)').fill('1 200')
  await panel.getByRole('button', { name: 'Uložit a poslat nájemníkovi' }).click()
  await expect(panel.getByText('Vyúčtování za 2025 už je zadané.')).toBeVisible()

  // A přeplatek: no charge, sent back separately and recorded.
  await panel.getByLabel('Období').fill('2024')
  await panel.getByLabel('Výsledek').selectOption('refund')
  await expect(panel.getByLabel('Splatnost nedoplatku')).toHaveCount(0)
  await panel.getByLabel('Částka (Kč)').fill('3 000')
  await panel.getByRole('button', { name: 'Uložit a poslat nájemníkovi' }).click()
  await expect(page.getByRole('status')).toContainText('Přeplatek 3 000 Kč pošlete nájemníkovi zvlášť.')
  const refund = panel.getByRole('listitem').filter({ hasText: 'Vyúčtování 2024' })
  await expect(refund).toContainText('Přeplatek k vrácení')
  await refund.getByRole('button', { name: 'Přeplatek vrácen' }).click()
  await panel.getByLabel('Datum vrácení').fill('2026-03-02')
  await panel.getByRole('button', { name: 'Zapsat vrácení' }).click()
  await expect(refund).toContainText('Přeplatek vrácen')
  await expect(refund).toContainText('vráceno 2. 3. 2026')

  // The tenant got both e-mails.
  await page.goto('/organizace/upozorneni')
  const log = page.getByRole('table', { name: 'Odeslané e-maily' })
  await expect(log.getByRole('row').filter({ hasText: 'Vyúčtování 2025' })).toContainText('nedoplatek')
  await expect(log.getByRole('row').filter({ hasText: 'Vyúčtování 2024' })).toContainText('přeplatek')

  // The tenant sees the file in the portal and the nedoplatek to pay.
  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), `/portal/${freshDemo.lease_2b}/dokumenty`)
  await expect(tenant.getByRole('list', { name: 'Dokumenty' })).toContainText('Vyúčtování 2025')
  await tenant.goto(`/portal/${freshDemo.lease_2b}/platby`)
  // In the payment history (collapsed by month).
  await expect(tenant.getByText('Nedoplatek z vyúčtování 2025').first()).toBeAttached()
  await context.close()

  // Deleted with its charge and document.
  await page.goto(`/smlouvy/${freshDemo.lease_2b}`)
  await debt.getByRole('button', { name: 'Smazat vyúčtování 2025' }).click()
  await panel.getByRole('button', { name: 'Smazat vyúčtování' }).click()
  await expect(page.getByRole('status')).toContainText('Vyúčtování 2025 je smazané.')
  await expect(debt).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Dokumenty' })).not.toContainText('Vyúčtování 2025')
})

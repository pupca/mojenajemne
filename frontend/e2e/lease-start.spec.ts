import { expect, expectAccessible, signIn, test, unique } from './fixtures'

/** First day of the month `offset` months from now, as yyyy-mm-dd. */
function monthStart(offset: number) {
  const now = new Date()
  const d = new Date(now.getFullYear(), now.getMonth() + offset, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

test('nová smlouva je koncept bez předpisů, spuštěním vzniknou předpisy', async ({ page, demo }, testInfo) => {
  const unit = `Byt 7G ${unique(testInfo)}`
  await signIn(page, demo.manager)
  await page.goto('/najemnici/novy')
  await page.getByLabel('Jméno a příjmení').fill('Tereza Spouštěcí')
  await page.getByLabel('E-mail', { exact: true }).fill('tereza@example.test')
  await page.getByLabel('Telefon', { exact: true }).fill('777 000 003')
  await page.getByLabel('Nová nemovitost').check()
  await page.getByLabel('Název nemovitosti').fill(unit)
  await page.getByLabel('Adresa').fill('Krátká 2, 110 00 Praha 1')
  // Began last month: starting it now also issues that month, unless left out.
  await page.getByLabel('Začátek nájmu').fill(monthStart(-1))
  await page.getByLabel('Cílový účet').fill('19-2000145399/0800')
  await page.getByLabel('Variabilní symbol').fill('2027007')
  await page.getByLabel('Částka (Kč)').nth(0).fill('15 000')
  await page.getByLabel('Částka (Kč)').nth(1).fill('2 000')
  await expect(page.getByLabel('Spustit nájem hned a vystavit předpisy')).not.toBeChecked()
  await page.getByRole('button', { name: 'Uložit nájemníka a smlouvu' }).click()

  await expect(page.getByRole('heading', { name: unit })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Koncept smlouvy' })).toBeVisible()
  await expect(page.getByText('Zatím nejsou vystavené žádné předpisy.')).toBeVisible()

  await page.getByRole('button', { name: 'Spustit nájem' }).click()
  const dialog = page.getByRole('dialog', { name: 'Spustit nájem' })
  await expect(dialog.getByText('Hned se vystaví:')).toBeVisible()
  const months = dialog.getByRole('listitem')
  await expect(months).toHaveCount(3) // last month, this month, next month (paid ahead)
  await expect(months.first()).toContainText('17 000 Kč')
  await expectAccessible(page)
  const past = dialog.getByLabel('Vystavit i uplynulé měsíce')
  await expect(past).toBeChecked()
  await past.uncheck()
  await expect(months).toHaveCount(2)
  await past.check()
  await expect(months).toHaveCount(3)

  await dialog.getByRole('button', { name: 'Spustit nájem' }).click()
  await expect(page.getByRole('status')).toContainText('Nájem běží')
  await expect(page.getByRole('heading', { name: 'Koncept smlouvy' })).toHaveCount(0)
  await expect(page.getByText('Zatím nejsou vystavené žádné předpisy.')).toHaveCount(0)
  await expect(page.getByText('Předepsáno celkem').locator('..')).toContainText('51 000 Kč')
})

import { expect, expectAccessible, signIn, test, unique } from './fixtures'

// #59: details for the lease contract, ready for foreign tenants (passport instead of rodné číslo).
test('údaje nájemníka do smlouvy: pas v průvodci, rodné číslo v úpravě', async ({ page, demo }, testInfo) => {
  const id = unique(testInfo)
  const name = `Olena Kovalenko ${id}`
  await signIn(page, demo.manager)
  await page.goto('/najemnici/novy')
  await page.getByLabel('Jméno a příjmení').fill(name)
  await page.getByLabel('E-mail', { exact: true }).fill('olena@example.test')
  await page.getByLabel('Telefon', { exact: true }).fill('+380 50 000 0000')
  await page.getByRole('button', { name: 'Údaje do smlouvy (nepovinné)' }).click()
  await page.getByLabel('Doklad totožnosti').selectOption('passport')
  await page.getByLabel('Číslo pasu').fill('FX000001')
  await page.getByLabel('Datum narození').fill('1995-02-03')
  await page.getByLabel('Trvalé bydliště').fill('Krátká 2, 110 00 Praha 1')
  await expectAccessible(page)
  await page.getByLabel('Nová nemovitost').check()
  await page.getByLabel('Název nemovitosti').fill(`Byt 8H ${id}`)
  await page.getByLabel('Adresa', { exact: true }).fill('Krátká 2, 110 00 Praha 1')
  await page.getByLabel('Začátek nájmu').fill('2027-01-01')
  await page.getByLabel('Cílový účet').fill('19-2000145399/0800')
  await page.getByLabel('Variabilní symbol').fill('2027008')
  await page.getByLabel('Částka (Kč)').nth(0).fill('14 000')
  await page.getByRole('button', { name: 'Uložit nájemníka a smlouvu' }).click()
  await expect(page.getByRole('heading', { name: `Byt 8H ${id}` })).toBeVisible()

  await page.getByRole('link', { name }).first().click()
  const details = page.getByRole('region', { name: 'Údaje do smlouvy' })
  await expect(details).toContainText('Pas')
  await expect(details).toContainText('FX000001')
  await expect(details).toContainText('3. 2. 1995')

  // Rodné číslo is checked and written as 123456/7890.
  await page.getByRole('button', { name: 'Upravit údaje' }).click()
  const dialog = page.getByRole('dialog', { name: 'Upravit nájemníka' })
  await dialog.getByLabel('Doklad totožnosti').selectOption('birth_number')
  await dialog.getByLabel('Rodné číslo').fill('12/34')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog.getByText('Rodné číslo má tvar 123456/7890')).toBeVisible()
  // The birth date comes from the rodné číslo once it is complete (#62).
  await dialog.getByLabel('Datum narození').fill('')
  await dialog.getByLabel('Rodné číslo').fill('9552031234')
  await expect(dialog.getByLabel('Datum narození')).toHaveValue('1995-02-03')
  // The account the tenant pays from (#77): checked, an IBAN is written as a Czech account.
  const account = dialog.getByLabel('Účet, ze kterého platí (nepovinné)')
  await account.fill('124/0800')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog.getByText(/modulo 11/)).toBeVisible()
  await account.fill('CZ65 0800 0000 1920 0014 5399')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog).toBeHidden()
  await expect(details).toContainText('955203/1234')
  await expect(page.getByText('Platí z účtu 19-2000145399/0800')).toBeVisible()
  await expectAccessible(page)

  // The list of tenants does not show the document.
  await page.goto('/najemnici')
  await expect(page.getByRole('link', { name }).first()).toBeVisible()
  await expect(page.getByText('955203/1234')).toHaveCount(0)
})

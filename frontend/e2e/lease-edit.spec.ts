import { expect, expectAccessible, signIn, test } from './fixtures'

test('správce upraví dobu nájmu a platební údaje a smaže smlouvu bez historie', async ({ page, freshDemo }) => {
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  const terms = page.getByRole('region', { name: 'Smlouva a dodatky' })
  await expect(terms).toContainText('Nájem od 1. 1. 2026')

  await terms.getByRole('button', { name: 'Upravit smlouvu' }).click()
  const dialog = page.getByRole('dialog', { name: 'Upravit smlouvu' })
  await expect(dialog.getByLabel('Začátek nájmu')).toBeEnabled()
  await dialog.getByLabel('Konec nájmu').fill('2027-12-31')
  await dialog.getByLabel('Variabilní symbol').fill('VS 26')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog.getByText('Variabilní symbol může obsahovat jen číslice.')).toBeVisible()
  await expectAccessible(page)
  // Another lease of the organization has this VS (#63).
  await dialog.getByLabel('Variabilní symbol').fill('2024001')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog.getByText('Tento variabilní symbol už má jiná smlouva. Vygenerujte jiný.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Vygenerovat' }).click()
  await expect(dialog.getByLabel('Variabilní symbol')).toHaveValue(/^[1-9]\d{5}$/)
  await dialog.getByLabel('Den splatnosti').fill('20')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Smlouva je uložená.')).toBeVisible()
  await expect(terms).toContainText('Nájem 1. 1. 2026 – 31. 12. 2027 · platí se předem, do 20. dne předchozího měsíce')

  // A lease without charges or payments can still be deleted.
  await terms.getByRole('button', { name: 'Upravit smlouvu' }).click()
  await dialog.getByRole('button', { name: 'Smazat smlouvu' }).click()
  const confirm = page.getByRole('dialog', { name: 'Smazat smlouvu?' })
  await expect(confirm).toContainText('nepůjde obnovit')
  await confirm.getByRole('button', { name: 'Smazat smlouvu' }).click()
  await expect(page).toHaveURL(/\/nemovitosti$/)
  await expect(page.getByText(/Smlouva na Byt 2B \(Jana Nováková\) je smazaná\./)).toBeVisible()
})

test('smlouvu s předpisy nejde smazat ani posunout její začátek', async ({ page, freshDemo }) => {
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  await page.getByRole('button', { name: 'Vystavit předpis' }).click()
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText(/je vystavený\./)).toBeVisible()

  const terms = page.getByRole('region', { name: 'Smlouva a dodatky' })
  await terms.getByRole('button', { name: 'Upravit smlouvu' }).click()
  const dialog = page.getByRole('dialog', { name: 'Upravit smlouvu' })
  await expect(dialog.getByLabel('Začátek nájmu')).toBeDisabled()
  await expect(dialog).toContainText('vystavené předpisy nebo platby')
  await dialog.getByRole('button', { name: 'Smazat smlouvu' }).click()
  const confirm = page.getByRole('dialog', { name: 'Smazat smlouvu?' })
  await expect(confirm).toContainText('Pokud nájem skončil, nastavte konec smlouvy.')
  await expect(confirm.getByRole('button', { name: 'Smazat smlouvu' })).toHaveCount(0)
})

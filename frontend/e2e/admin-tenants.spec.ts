/* Administrace → nájemníci organizace (#120): edit, portal invitation, delete only without leases. */
import { expect, expectAccessible, signIn, test } from './fixtures'

test('administrace: nájemník – úprava, pozvánka do portálu a smazání', async ({ page, freshDemo: demo }) => {
  await signIn(page, demo.email('platforma@example.test'), `/admin/organizace/${demo.pilot}`)
  const tenants = page.getByRole('table', { name: 'Nájemníci organizace' })
  await tenants.getByRole('link', { name: 'Tomáš Beneš' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Tomáš Beneš' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Byt 2B' })).toBeVisible()
  await expectAccessible(page)

  // The app's validation: a tenant with a lease keeps an e-mail; a rodné číslo has its form.
  await page.getByRole('button', { name: 'Upravit údaje' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel('E-mail').fill('')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(dialog.getByText('Nájemník smlouvy musí mít e-mail.')).toBeVisible()
  await dialog.getByLabel('E-mail').fill(demo.email('tomas.benes@example.test'))
  await dialog.getByLabel('Telefon').fill('+420 600 000 222')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Údaje nájemníka jsou uložené.')).toBeVisible()
  await expect(page.getByText(/\+420 600 000 222/)).toBeVisible()

  await page.getByRole('button', { name: 'Pozvat do portálu' }).click()
  await expect(
    page.getByText(`Pozvánka do portálu je odeslaná na ${demo.email('tomas.benes@example.test')}.`),
  ).toBeVisible()
  await expect(page.getByRole('button', { name: 'Poslat pozvánku znovu' })).toBeVisible()

  // A tenant with a lease stays.
  await page.getByRole('button', { name: 'Smazat nájemníka' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Smazat nájemníka' }).click()
  await expect(dialog.getByText('Nájemník má smlouvy. Nejdřív je smažte na stránce smlouvy.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Zrušit' }).click()

  // Its lease deleted on the lease page (#121), the tenant can go too.
  await page.getByRole('link', { name: 'Byt 2B' }).click()
  await page.getByRole('button', { name: 'Smazat smlouvu' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat smlouvu i s historií' }).click()
  await expect(page).toHaveURL(new RegExp(`/admin/organizace/${demo.pilot}$`))
  await tenants.getByRole('link', { name: 'Tomáš Beneš' }).click()
  await page.getByRole('button', { name: 'Smazat nájemníka' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat nájemníka' }).click()
  await expect(page.getByText('Nájemník Tomáš Beneš je smazaný.')).toBeVisible()
  await expect(tenants.getByRole('link', { name: 'Tomáš Beneš' })).toHaveCount(0)

  await page.goto('/admin/audit')
  await expect(
    page.getByRole('table', { name: 'Audit' }).getByRole('row').filter({ hasText: 'Úprava nájemníka' }).first(),
  ).toBeVisible()
})

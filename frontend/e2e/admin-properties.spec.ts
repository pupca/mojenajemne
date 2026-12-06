/* Administrace → nemovitosti organizace (#119): create, edit, delete without leases. */
import { expect, expectAccessible, signIn, test } from './fixtures'

test('administrace: nemovitost – založit, upravit, smazat a se smlouvou nejde', async ({ page, freshDemo: demo }) => {
  await signIn(page, demo.email('platforma@example.test'), `/admin/organizace/${demo.pilot}`)
  const properties = page.getByRole('table', { name: 'Nemovitosti organizace' })
  await expect(properties.getByRole('row').filter({ hasText: 'Byt 2B' })).toBeVisible()

  await page.getByRole('button', { name: 'Přidat nemovitost' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Založit nemovitost' }).click()
  await expect(dialog.getByLabel('Název')).toHaveAttribute('aria-invalid', 'true')
  await dialog.getByLabel('Název').fill('Byt 4D')
  await dialog.getByLabel('Adresa').fill('Pod Dvorem 12, Praha')
  await dialog.getByRole('button', { name: 'Založit nemovitost' }).click()
  await expect(page.getByText('Nemovitost Byt 4D je založená.')).toBeVisible()
  await expectAccessible(page)

  await properties.getByRole('link', { name: 'Byt 4D' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Byt 4D' })).toBeVisible()
  await page.getByRole('button', { name: 'Upravit nemovitost' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Název').fill('Byt 4D (podkroví)')
  await dialog.getByLabel('Stav').selectOption('inactive')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Nemovitost Byt 4D (podkroví) je uložená.')).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: 'Byt 4D (podkroví)' })).toBeVisible()

  await page.getByRole('button', { name: 'Upravit parametry' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Dispozice').fill('2+kk')
  await dialog.getByLabel('Plocha (m²)').fill('48,5')
  await dialog.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Parametry jsou uložené.')).toBeVisible()
  await expect(page.getByText('48,5 m²')).toBeVisible()
  await expectAccessible(page)

  await page.getByRole('button', { name: 'Smazat nemovitost' }).click()
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Smazat/ })
    .click()
  await expect(page).toHaveURL(new RegExp(`/admin/organizace/${demo.pilot}$`))
  await expect(page.getByText('Nemovitost Byt 4D (podkroví) je smazaná.')).toBeVisible()
  await expect(properties.getByRole('link', { name: /Byt 4D/ })).toHaveCount(0)

  // A property with leases stays; its leases link to their admin pages.
  await properties.getByRole('link', { name: 'Byt 2B' }).click()
  await expect(page.getByRole('link', { name: /Jana Nováková/ })).toBeVisible()
  await page.getByRole('button', { name: 'Smazat nemovitost' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: /Smazat/ }).click()
  await expect(dialog.getByText(/Nejdřív je smažte na stránce smlouvy v Administraci\./)).toBeVisible()

  await page.goto('/admin/audit')
  await expect(
    page.getByRole('table', { name: 'Audit' }).getByRole('row').filter({ hasText: 'Úprava nemovitosti' }).first(),
  ).toBeVisible()
})

import { type Page, type TestInfo } from '@playwright/test'
import { expect, expectAccessible, signIn, test } from './fixtures'

/** The organization menu is in the sidebar, which phones open first. */
async function openOrganizationMenu(page: Page, testInfo: TestInfo) {
  if (testInfo.project.name === 'mobile')
    await page.getByRole('button', { name: 'Zobrazit nebo skrýt navigaci' }).click()
  await page
    .getByRole('button', { name: /Organizace/ })
    .first()
    .click()
}

test('vlastník pozve člověka, změní mu roli a odebere ho', async ({ page, freshDemo }, testInfo) => {
  await signIn(page, freshDemo.manager)
  await openOrganizationMenu(page, testInfo)
  await page.getByRole('menuitem', { name: 'Lidé v organizaci' }).click()
  await expect(page.getByRole('heading', { name: 'Lidé v organizaci', level: 1 })).toBeVisible()
  await expect(page.getByRole('row', { name: /Petra Správcová \(vy\)/ })).toContainText('Vlastník organizace')

  await page.getByRole('button', { name: 'Pozvat člověka' }).click()
  const dialog = page.getByRole('dialog', { name: 'Pozvat člověka' })
  await dialog.getByLabel('Jméno a příjmení').fill('Eva Malá')
  await dialog.getByLabel('E-mail').fill('eva')
  await dialog.getByRole('button', { name: 'Poslat pozvánku' }).click()
  await expect(dialog.getByText('Zadejte platný e-mail.')).toBeVisible()
  const email = freshDemo.email('eva.mala@example.test')
  await dialog.getByLabel('E-mail').fill(email)
  await expect(dialog).toContainText('Eviduje nemovitosti')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Poslat pozvánku' }).click()
  await expect(page.getByText(`Pozvánka je odeslaná na ${email}.`)).toBeVisible()
  const eva = page.getByRole('row', { name: /Eva Malá/ })
  await expect(eva).toContainText('Správce')
  await expect(eva).toContainText('Pozvánka odeslána')
  await expectAccessible(page)

  await page.getByRole('button', { name: 'Akce pro Eva Malá' }).click()
  await page.getByRole('menuitem', { name: 'Udělat vlastníkem' }).click()
  await expect(page.getByText('Eva Malá je teď vlastník organizace.')).toBeVisible()
  await expect(eva).toContainText('Vlastník organizace')

  await page.getByRole('button', { name: 'Akce pro Eva Malá' }).click()
  await page.getByRole('menuitem', { name: 'Poslat pozvánku znovu' }).click()
  await expect(page.getByText(`Pozvánka je znovu odeslaná na ${email}.`)).toBeVisible()

  await page.getByRole('button', { name: 'Akce pro Eva Malá' }).click()
  await page.getByRole('menuitem', { name: 'Odebrat z organizace' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Odebrat' }).click()
  await expect(page.getByText('Eva Malá už v organizaci není.')).toBeVisible()
  await expect(eva).toHaveCount(0)
})

test('člověk ve dvou organizacích mezi nimi přepíná', async ({ page, freshDemo }, testInfo) => {
  const karel = freshDemo.email('spravce@druha.test')
  await signIn(page, freshDemo.manager, '/organizace/lide')
  await page.getByRole('button', { name: 'Pozvat člověka' }).click()
  const dialog = page.getByRole('dialog', { name: 'Pozvat člověka' })
  await dialog.getByLabel('E-mail').fill(karel)
  await dialog.getByLabel('Role').selectOption('manager')
  await dialog.getByRole('button', { name: 'Poslat pozvánku' }).click()
  await expect(page.getByRole('row', { name: /Karel Druhý/ })).toBeVisible()
  await page.context().clearCookies()

  // Karel manages his own organization and now helps in Pilot too, without its people menu rights.
  await signIn(page, karel, '/nemovitosti')
  await expect(page.getByRole('link', { name: 'Byt 1A', exact: true })).toBeVisible()
  await openOrganizationMenu(page, testInfo)
  await page.getByRole('menuitem', { name: `Pilot ${freshDemo.ns}` }).click()
  await expect(page).toHaveURL(/\/prehled$/)
  await page.goto('/nemovitosti')
  await expect(page.getByRole('link', { name: 'Byt 2B', exact: true })).toBeVisible()
  await page.goto('/organizace/lide')
  await expect(page.getByText('Lidi zve a jejich role mění vlastník organizace.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Pozvat člověka' })).toHaveCount(0)
})

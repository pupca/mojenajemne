import { expect, expectAccessible, openOrganizationMenu, signIn, test } from './fixtures'

test('vlastník vyplní pronajímatele a kontaktní osoby, nájemník je vidí v portálu', async ({
  page,
  browser,
  freshDemo,
}, testInfo) => {
  await signIn(page, freshDemo.manager)
  await openOrganizationMenu(page, testInfo)
  await page.getByRole('menuitem', { name: 'Pronajímatel a kontakty' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Pronajímatel a kontakty' })).toBeVisible()
  await expect(page.getByText('Zatím žádné kontaktní osoby.')).toBeVisible()
  await expectAccessible(page)

  // The landlord: a company, with a wrong IČ first.
  const landlord = page.getByRole('region', { name: 'Pronajímatel' })
  await landlord.getByLabel('Pronajímatel je').selectOption('company')
  await landlord.getByLabel('Název firmy').fill('Pilot Reality s.r.o.')
  await landlord.getByLabel('IČ', { exact: true }).fill('27450909')
  await landlord.getByLabel('Sídlo').fill('Pod Dvorem 12, 160 00 Praha 6')
  await landlord.getByLabel('Telefon pro nájemníky').fill('+420 777 000 111')
  await landlord.getByRole('button', { name: 'Uložit údaje' }).click()
  await expect(landlord.getByText('Toto IČ neexistuje, zkontrolujte číslice.')).toBeVisible()
  await landlord.getByLabel('IČ', { exact: true }).fill('2745 0902')
  await landlord.getByRole('button', { name: 'Uložit údaje' }).click()
  await expect(page.getByText('Údaje pronajímatele jsou uložené.')).toBeVisible()
  await expect(landlord.getByLabel('IČ', { exact: true })).toHaveValue('27450902')

  // Contacts: one prefilled from a manager, one only for managers; then the order.
  const contacts = page.getByRole('region', { name: 'Kontaktní osoby' })
  await contacts.getByRole('button', { name: 'Přidat kontakt' }).click()
  let dialog = page.getByRole('dialog', { name: 'Přidat kontakt' })
  await dialog.getByLabel('Předvyplnit ze správce').selectOption({ label: 'Petra Správcová' })
  await expect(dialog.getByLabel('E-mail')).toHaveValue(freshDemo.manager)
  await dialog.getByLabel('Role').fill('správce')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Přidat' }).click()
  await expect(page.getByText('Kontakt Petra Správcová je přidaný.')).toBeVisible()

  await contacts.getByRole('button', { name: 'Přidat kontakt' }).click()
  dialog = page.getByRole('dialog', { name: 'Přidat kontakt' })
  await dialog.getByLabel('Jméno a příjmení').fill('Karel Domovník')
  await dialog.getByRole('button', { name: 'Přidat' }).click()
  await expect(dialog.getByText('Vyplňte telefon nebo e-mail.')).toBeVisible()
  await dialog.getByLabel('Telefon').fill('777 000 222')
  await dialog.getByLabel('Ukázat nájemníkům').click()
  await dialog.getByRole('button', { name: 'Přidat' }).click()
  await expect(page.getByText('Kontakt Karel Domovník je přidaný.')).toBeVisible()

  const list = contacts.getByRole('list', { name: 'Kontaktní osoby' })
  await expect(list.getByRole('listitem')).toHaveText([/Petra Správcová/, /Karel Domovník.*Jen pro správce/])
  await contacts.getByRole('button', { name: 'Posunout Karel Domovník výš' }).click()
  await expect(list.getByRole('listitem')).toHaveText([/Karel Domovník/, /Petra Správcová/])
  await expectAccessible(page)

  await contacts.getByRole('button', { name: 'Akce pro Karel Domovník' }).click()
  await page.getByRole('menuitem', { name: 'Smazat' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat' }).click()
  await expect(page.getByText('Kontakt Karel Domovník je smazaný.')).toBeVisible()
  await expect(list.getByRole('listitem')).toHaveCount(1)

  // The tenant: the landlord card with links to call or write.
  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), `/portal/${freshDemo.lease_2b}`)
  const card = tenant.getByRole('region', { name: 'Váš pronajímatel' })
  await expect(card).toContainText('Pilot Reality s.r.o.')
  await expect(card).toContainText('IČ 27450902')
  await expect(card).toContainText('Pod Dvorem 12, 160 00 Praha 6')
  await expect(card.getByRole('link', { name: '+420 777 000 111' })).toHaveAttribute('href', 'tel:+420777000111')
  const petra = card.getByRole('list', { name: 'Kontaktní osoby' }).getByRole('listitem')
  await expect(petra).toHaveCount(1)
  await expect(petra).toContainText('Petra Správcová · správce')
  await expect(petra.getByRole('link', { name: freshDemo.manager })).toHaveAttribute(
    'href',
    `mailto:${freshDemo.manager}`,
  )
  await expect(tenant.getByText('řešte s pronajímatelem')).toHaveCount(0)
  await expectAccessible(tenant)
  await context.close()
})

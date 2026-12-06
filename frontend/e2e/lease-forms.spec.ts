import AxeBuilder from '@axe-core/playwright'
import { type Page } from '@playwright/test'
import { expect, signIn, test, unique } from './fixtures'


async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help} @ ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([])
}

test('správce přidá nájemníka se smlouvou a potvrdí dodatek', async ({ page, demo }, testInfo) => {
  // Both projects share one database, so each creates its own property.
  const unit = `Byt 5E ${unique(testInfo)}`
  await signIn(page, demo.manager)

  // New tenant (with a co-tenant) in a new property.
  await page.goto('/najemnici')
  await page.getByRole('link', { name: 'Nový nájemník' }).click()
  await expect(page.getByRole('heading', { name: 'Nový nájemník' })).toBeVisible()
  await page.getByLabel('Jméno a příjmení').fill('Kristýna Dvořáková-Procházková')
  await page.getByRole('button', { name: 'Přidat dalšího nájemníka' }).click()
  await page.getByLabel('Další nájemník', { exact: true }).fill('Václav Dvořák')
  await page.getByLabel('Nová nemovitost').check()
  await page.getByLabel('Název nemovitosti').fill(unit)
  await page.getByLabel('Adresa').fill('Dlouhá 1, 110 00 Praha 1')
  await page.getByLabel('Začátek nájmu').fill('2027-01-01')
  await page.getByLabel('Den splatnosti v měsíci').fill('10')
  await page.getByLabel('Cílový účet').fill('19-2000145399/0800')
  await page.getByLabel('Variabilní symbol').fill('12A')
  const amounts = page.getByLabel('Částka (Kč)')
  await amounts.nth(0).fill('18 500')
  await amounts.nth(1).fill('2 500')
  await expect(page.getByText('Měsíčně celkem')).toContainText('21 000 Kč')
  await page.getByLabel('Výše jistoty (Kč)').fill('42 000')
  await expectAccessible(page)

  // A server-side field error is shown next to the field and nothing is created.
  await page.getByRole('button', { name: 'Uložit nájemníka a smlouvu' }).click()
  await expect(page.getByText('Variabilní symbol může obsahovat jen číslice.')).toBeVisible()
  await page.getByLabel('Variabilní symbol').fill('2027005')
  // The app writes to the tenant: e-mail and phone are required, for co-tenants optional.
  await expect(page.getByLabel('E-mail (nepovinné)')).toBeVisible()
  await page.getByRole('button', { name: 'Uložit nájemníka a smlouvu' }).click()
  await expect(page.getByText('Nájemník smlouvy musí mít telefon.')).toBeVisible()
  await page.getByLabel('E-mail', { exact: true }).fill('kristyna@example.test')
  await page.getByLabel('Telefon', { exact: true }).fill('+420 777 000 004')
  await page.getByRole('button', { name: 'Uložit nájemníka a smlouvu' }).click()

  await expect(page.getByRole('heading', { name: unit })).toBeVisible()
  await expect(page.getByRole('status')).toContainText('je založená')
  const terms = page.getByRole('region', { name: 'Smlouva a dodatky' })
  await expect(terms.getByText('Měsíční položky od 1. 1. 2027')).toBeVisible()
  await expect(terms.getByText('21 000 Kč')).toBeVisible()
  // The deposit asked at creation (#42), due at the start of the lease.
  const deposit = page.getByRole('region', { name: 'Jistota' })
  await expect(deposit).toContainText('42 000')
  await expect(deposit).toContainText('1. 1. 2027')

  // The co-tenant is a detail of the lease (#78): edited here, not listed among the tenants.
  await expect(terms).toContainText('Další nájemníci: Václav Dvořák')
  await terms.getByRole('button', { name: 'Upravit další nájemníky' }).click()
  const people = page.getByRole('dialog', { name: 'Další nájemníci' })
  await people.getByRole('button', { name: 'Přidat dalšího nájemníka' }).click()
  await people.getByRole('button', { name: 'Uložit' }).click()
  await expect(people.getByText('Zadejte jméno a příjmení.')).toBeVisible()
  await people.getByLabel('Další nájemník', { exact: true }).nth(1).fill('Ota Dvořák')
  await expectAccessible(page)
  await people.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('Další nájemníci jsou uložení.')
  await expect(terms).toContainText('Další nájemníci: Václav Dvořák, Ota Dvořák')
  await expect(page.getByRole('main')).toContainText('Kristýna Dvořáková-Procházková, Václav Dvořák, Ota Dvořák')

  // Amendment: rent up from March, parking spot for March–June.
  await terms.getByRole('button', { name: 'Nový dodatek' }).click()
  await terms.getByLabel('Účinnost od').fill('2027-03-01')
  await expect(terms.getByLabel('Položka')).toHaveValue('rent')
  await terms.getByLabel('Nová částka (Kč)').fill('19 000')
  await terms.getByRole('button', { name: 'Přidat změnu' }).click()
  await terms.getByLabel('Typ změny').nth(1).selectOption('add_item')
  await terms.getByLabel('Popis položky').fill('Stání E2')
  await terms.getByLabel('Částka měsíčně (Kč)').fill('1 200')
  await terms.getByLabel('Platnost do (nepovinné)').fill('2027-06-30')
  await expectAccessible(page)
  await terms.getByRole('button', { name: 'Pokračovat na náhled' }).click()

  const preview = page.getByRole('region', { name: 'Náhled: Dodatek č. 1' })
  await expect(preview.getByText('Měsíčně nově')).toBeVisible()
  await expect(preview).toContainText('22 700 Kč')
  await expect(preview).toContainText('+ 1 700 Kč')
  await expect(preview).toContainText('nová položka')
  await expectAccessible(page)
  await preview.getByRole('button', { name: 'Potvrdit dodatek' }).click()
  await expect(page.getByRole('status')).toContainText('Dodatek č. 1 je potvrzený')
  await expect(terms.getByText('Naplánovaný')).toBeVisible()
  await expect(terms.getByText('Naplánované změny')).toBeVisible()
  await expect(terms.getByText('Stání E2')).toBeVisible()

  // A draft can be thrown away.
  await terms.getByRole('button', { name: 'Nový dodatek' }).click()
  await terms.getByLabel('Účinnost od').fill('2027-07-01')
  await terms.getByLabel('Nová částka (Kč)').fill('20 000')
  await terms.getByRole('button', { name: 'Pokračovat na náhled' }).click()
  await page.getByRole('region', { name: 'Náhled: Dodatek č. 2' }).getByRole('button', { name: 'Smazat koncept' }).click()
  await expect(page.getByRole('status')).toContainText('Koncept Dodatek č. 2 je smazaný')
  await expect(terms.getByText('Dodatek č. 2')).toHaveCount(0)

  // A payment is cancelled through a dialog that requires a reason.
  await page.getByRole('button', { name: 'Zaznamenat platbu' }).click()
  await page.getByLabel('Datum přijetí').fill('2027-01-05')
  await page.getByLabel('Částka (Kč)').fill('1 000')
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('Platba 1 000 Kč je zaznamenaná')
  await page.getByRole('button', { name: 'Stornovat' }).click()
  const dialog = page.getByRole('dialog', { name: 'Stornovat platbu' })
  await dialog.getByRole('button', { name: 'Stornovat platbu' }).click()
  await expect(dialog.getByText('Uveďte důvod storna.')).toBeVisible()
  await dialog.getByLabel('Důvod storna').fill('Chybně zadaná částka')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Stornovat platbu' }).click()
  await expect(page.getByRole('status')).toContainText('Platba je stornovaná')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByText('Storno: Chybně zadaná částka')).toBeVisible()

  // Survives a reload.
  await page.reload()
  await expect(page.getByRole('status')).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Smlouva a dodatky' }).getByText('Dodatek č. 1')).toBeVisible()
  await page.screenshot({ path: `test-results/lease-forms-${testInfo.project.name}.png`, fullPage: true })

  // The tenant is a person with this lease, and the property lists her in its history.
  await page.getByRole('link', { name: 'Kristýna Dvořáková-Procházková' }).first().click()
  await expect(page.getByRole('heading', { name: 'Kristýna Dvořáková-Procházková' })).toBeVisible()
  await expect(page.getByText('spolu s Václav Dvořák, Ota Dvořák')).toBeVisible()
  await page.goto('/najemnici')
  await expect(page.getByRole('link', { name: 'Kristýna Dvořáková-Procházková' })).toBeVisible()
  await expect(page.getByText('Václav Dvořák')).toHaveCount(0)
  await page.getByRole('link', { name: 'Kristýna Dvořáková-Procházková' }).click()
  await page.getByRole('link', { name: unit, exact: true }).click()
  await expect(page.getByRole('heading', { name: unit })).toBeVisible()
  const history = page.getByRole('region', { name: 'Historie nájemníků' })
  await expect(history.getByRole('link', { name: 'Kristýna Dvořáková-Procházková', exact: true })).toBeVisible()
  await expectAccessible(page)
})

import { expect, expectAccessible, signIn, test } from './fixtures'

test('administrace: organizace, hledání správce i nájemníka a audit', async ({ page, demo }, testInfo) => {
  // A superadmin without any organization lands straight in Administrace.
  await signIn(page, demo.email('platforma@example.test'), '/')
  await expect(page).toHaveURL(/\/admin\/organizace$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Organizace' })).toBeVisible()
  const orgs = page.getByRole('table', { name: 'Organizace' })
  // Fresh namespaces of other tests start with this one: match the whole name.
  const pilot = orgs.getByRole('row').filter({ has: page.getByRole('cell', { name: `Pilot ${demo.ns}`, exact: true }) })
  await expect(pilot).toContainText(demo.email('spravce@pilot.test'))
  await expectAccessible(page)

  const menu = async (name: string) => {
    if (testInfo.project.name === 'mobile')
      await page.getByRole('button', { name: 'Zobrazit nebo skrýt navigaci' }).click()
    await page.getByRole('link', { name }).click()
  }
  await menu('Uživatelé')
  await expect(page.getByRole('heading', { level: 1, name: 'Uživatelé' })).toBeVisible()
  await page.getByLabel('Hledat podle e-mailu nebo jména').fill(demo.email('jana.novakova@example.test'))
  const users = page.getByRole('table', { name: 'Uživatelé' })
  await expect(users.getByRole('row')).toHaveCount(2) // Header and Jana.
  await expect(users).toContainText(`Byt 2B · Pilot ${demo.ns}`)
  await page.getByLabel('Hledat podle e-mailu nebo jména').fill(demo.manager)
  await expect(users.getByRole('row')).toHaveCount(2)
  await expect(users).toContainText(`Pilot ${demo.ns} (vlastník)`)
  await expectAccessible(page)

  await menu('Audit')
  await expect(page.getByRole('heading', { level: 1, name: 'Audit' })).toBeVisible()
})

test('běžný správce administraci nevidí', async ({ page, demo }) => {
  await signIn(page, demo.manager, '/admin')
  // Not a superadmin: the app itself, nothing in the menu, and the API says it does not exist.
  await expect(page).toHaveURL(/\/prehled$/)
  await expect(page.getByText('Administrace')).toHaveCount(0)
  const response = await page.request.get('/api/admin/organizations/')
  expect(response.status()).toBe(404)
})

test('přihlásit se jako správce a jako nájemník, s pruhem a návratem odhlášením', async ({ page, demo }) => {
  const operator = demo.email('platforma@example.test')
  async function switchTo(email: string) {
    await signIn(page, operator, '/admin/uzivatele')
    await page.getByLabel('Hledat podle e-mailu nebo jména').fill(email)
    const users = page.getByRole('table', { name: 'Uživatelé' })
    await expect(users.getByRole('row')).toHaveCount(2)
    await users.getByRole('button', { name: 'Přihlásit se jako' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('Přepnutí se zapíše do auditu.')
    await dialog.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  }

  // The manager: their app, with the banner saying who switched.
  await switchTo(demo.manager)
  await expect(page).toHaveURL(/\/prehled$/)
  const banner = page.getByRole('status').filter({ hasText: 'přes administraci' })
  await expect(banner).toContainText('Petra Správcová')
  await expect(banner).toContainText(operator)
  await expect(page.getByRole('heading', { level: 1, name: 'Přehled' })).toBeVisible()
  await expectAccessible(page)
  // Back only by logging out.
  await banner.getByRole('button', { name: 'Odhlásit se' }).click()
  await expect(page.getByRole('button', { name: 'Přihlásit se', exact: true })).toBeVisible()

  // The tenant: their portal, straight on their only lease.
  await switchTo(demo.email('jana.novakova@example.test'))
  await expect(page.getByRole('heading', { level: 1, name: 'Byt 2B' })).toBeVisible()
  await expect(banner).toContainText('Jana Nováková')
  await expectAccessible(page)

  // The audit lists both switches (the platform audit is shared by parallel runs: only ours).
  await banner.getByRole('button', { name: 'Odhlásit se' }).click()
  await signIn(page, operator, '/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  const ours = audit
    .getByRole('row')
    .filter({ hasText: 'Přihlášení jako uživatel' })
    .filter({ has: page.getByRole('cell', { name: operator, exact: true }) })
  await expect(ours).toHaveCount(2)
})

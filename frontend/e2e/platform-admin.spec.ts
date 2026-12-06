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

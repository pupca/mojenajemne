import { expect, expectAccessible, signIn, test, unique } from './fixtures'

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
    await users.getByRole('button', { name: /^Akce pro/ }).click()
    await page.getByRole('menuitem', { name: 'Přihlásit se jako' }).click()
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

test('administrace: založit organizaci, lidé, přejmenování a upozornění v detailu', async ({
  page,
  demo,
}, testInfo) => {
  const tag = unique(testInfo).replace(/\W+/g, '-')
  const name = `Nová správa ${demo.ns} ${tag}`
  const owner = demo.email(`vlastnik-${tag}@nova.test`)
  await signIn(page, demo.email('platforma@example.test'), '/admin/organizace')

  await page.getByRole('button', { name: 'Založit organizaci' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Název organizace').fill(name)
  await dialog.getByLabel('E-mail vlastníka').fill('neni-email')
  await dialog.getByRole('button', { name: 'Založit a pozvat' }).click()
  await expect(dialog.getByText('Zadejte platný e-mail.')).toBeVisible()
  await dialog.getByLabel('E-mail vlastníka').fill(owner)
  await dialog.getByLabel('Jméno a příjmení vlastníka').fill('Eva Nová')
  await dialog.getByRole('button', { name: 'Založit a pozvat' }).click()

  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()
  const people = page.getByRole('table')
  await expect(people).toContainText('Eva Nová')
  await expect(people).toContainText('Vlastník organizace')
  await expect(page.getByText(/@avize\./)).toBeVisible()
  await expectAccessible(page)

  // The only owner stays an owner.
  await people.getByRole('button', { name: 'Akce pro Eva Nová' }).click()
  await page.getByRole('menuitem', { name: 'Změnit na správce' }).click()
  await expect(page.getByText('Organizace musí mít aspoň jednoho vlastníka.', { exact: false })).toBeVisible()

  await page.getByRole('button', { name: 'Pozvat člověka' }).click()
  const invite = page.getByRole('dialog')
  const manager = demo.email(`spravce-${tag}@nova.test`)
  await invite.getByLabel('E-mail').fill(manager)
  await invite.getByRole('button', { name: 'Poslat pozvánku' }).click()
  await expect(page.getByText(`Pozvánka je odeslaná na ${manager}.`)).toBeVisible()
  await expect(people.getByRole('row')).toHaveCount(3)

  await page.getByLabel('Název', { exact: true }).fill(`${name} s.r.o.`)
  await page.getByRole('button', { name: 'Přejmenovat' }).click()
  await expect(page.getByRole('heading', { level: 1, name: `${name} s.r.o.` })).toBeVisible()
  await page.getByLabel('Upomínky dlužníkům').click()
  await expect(page.getByText('Upomínky dlužníkům: zapnuto.')).toBeVisible()
  await page.reload()
  await expect(page.getByLabel('Upomínky dlužníkům')).toBeChecked()

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of ['Založení organizace', 'Pozvání do organizace', 'Změna organizace'])
    await expect(audit.getByRole('row').filter({ hasText: action }).filter({ hasText: name }).first()).toBeVisible()
})

test('administrace: pozastavit a obnovit organizaci', async ({ page, demo }, testInfo) => {
  const tag = unique(testInfo).replace(/\W+/g, '-')
  const name = `Pozastavená ${demo.ns} ${tag}`
  await signIn(page, demo.email('platforma@example.test'), '/admin/organizace')
  await page.getByRole('button', { name: 'Založit organizaci' }).click()
  const create = page.getByRole('dialog')
  await create.getByLabel('Název organizace').fill(name)
  await create.getByLabel('E-mail vlastníka').fill(demo.email(`vlastnik-${tag}@pozastavena.test`))
  await create.getByRole('button', { name: 'Založit a pozvat' }).click()
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()

  await page.getByRole('button', { name: 'Pozastavit organizaci' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Pozastavit', exact: true }).click()
  await expect(dialog.getByText('Uveďte důvod.')).toBeVisible()
  await dialog.getByLabel('Důvod').fill('Konec pilotu')
  await dialog.getByRole('button', { name: 'Pozastavit', exact: true }).click()
  await expect(page.getByText(/Pozastavená od .*Důvod: Konec pilotu\. Nikdo/)).toBeVisible()
  await expectAccessible(page)

  await page.getByRole('link', { name: 'Všechny organizace' }).click()
  const row = page.getByRole('table', { name: 'Organizace' }).getByRole('row').filter({ hasText: name })
  await expect(row).toContainText('Pozastavená')
  await row.getByRole('link', { name }).click()

  await page.getByRole('button', { name: 'Obnovit organizaci' }).click()
  await expect(page.getByText('Organizace je znovu v provozu.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Pozastavit organizaci' })).toBeVisible()

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of ['Pozastavení organizace', 'Obnovení organizace'])
    await expect(audit.getByRole('row').filter({ hasText: action }).filter({ hasText: name })).toBeVisible()
})

test('administrace: odkaz na heslo, superadmin a deaktivace uživatele', async ({ page, freshDemo }) => {
  const demo = freshDemo
  await signIn(page, demo.email('platforma@example.test'), '/admin/uzivatele')
  await page.getByLabel('Hledat podle e-mailu nebo jména').fill(demo.manager)
  const users = page.getByRole('table', { name: 'Uživatelé' })
  await expect(users.getByRole('row')).toHaveCount(2)
  const row = users.getByRole('row').nth(1)
  const act = async (item: string) => {
    await row.getByRole('button', { name: /^Akce pro/ }).click()
    await page.getByRole('menuitem', { name: item }).click()
  }

  await act('Poslat odkaz na heslo')
  await expect(page.getByText(`Odkaz pro nastavení hesla odešel na ${demo.manager}.`)).toBeVisible()

  await act('Udělat superadminem')
  await page.getByRole('dialog').getByRole('button', { name: 'Udělat superadminem' }).click()
  await expect(row.getByText('Superadmin')).toBeVisible()
  await expect(page.getByText(/je teď superadmin\./)).toBeVisible()
  await act('Odebrat superadmina')
  await page.getByRole('dialog').getByRole('button', { name: 'Odebrat' }).click()
  await expect(row.getByText('Superadmin')).toHaveCount(0)

  await act('Deaktivovat')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Nepřihlásí se heslem ani přes Google')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Deaktivovat' }).click()
  await expect(row.getByText('Deaktivovaný')).toBeVisible()
  const refused = await page.request.post('/api/auth/login/', {
    data: { username: demo.manager, password: 'x' },
    headers: { 'X-CSRFToken': (await page.context().cookies()).find((c) => c.name === 'csrftoken')?.value ?? '' },
  })
  expect(refused.status()).toBe(400)

  await act('Znovu aktivovat')
  await page.getByRole('dialog').getByRole('button', { name: 'Aktivovat' }).click()
  await expect(row.getByText('Deaktivovaný')).toHaveCount(0)

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of [
    'Odkaz na heslo',
    'Udělení superadmina',
    'Odebrání superadmina',
    'Deaktivace účtu',
    'Aktivace účtu',
  ])
    await expect(
      audit.getByRole('row').filter({ hasText: action }).filter({ hasText: demo.manager }).first(),
    ).toBeVisible()
})

test('administrace: e-maily napříč organizacemi i bez organizace', async ({ page, demo }, testInfo) => {
  await signIn(page, demo.email('platforma@example.test'), '/admin/emaily')
  // A password reset e-mail belongs to no organization.
  const csrf = (await page.context().cookies()).find((c) => c.name === 'csrftoken')?.value ?? ''
  await page.request.post('/api/auth/password/reset/', {
    data: { email: demo.manager },
    headers: { 'X-CSRFToken': csrf },
  })
  await page.reload()
  await expect(page.getByRole('heading', { level: 1, name: 'E-maily' })).toBeVisible()
  await expect(page.getByText(/Za posledních 7 dní/)).toBeVisible()

  await page.getByLabel('Organizace').selectOption('none')
  await page.getByLabel('Hledat v příjemcích a předmětu').fill(demo.manager)
  const table = page.getByRole('table', { name: 'E-maily' })
  const row = table.getByRole('row').filter({ hasText: demo.manager }).first()
  await expect(row).toContainText('bez organizace')
  await expect(row).toContainText('Obnova hesla')
  await expect(row).toContainText('Odesláno')
  await expectAccessible(page)

  await page.getByLabel('Jen neodeslané').click()
  await expect(table.getByRole('row').filter({ hasText: demo.manager })).toHaveCount(0)
  if (testInfo.project.name === 'mobile')
    await page.getByRole('button', { name: 'Zobrazit nebo skrýt navigaci' }).click()
  await expect(page.getByRole('link', { name: 'E-maily' })).toBeVisible()
})

test('administrace: avíza podle organizací, zdroj a opakované zpracování', async ({ page, demo }) => {
  await signIn(page, demo.email('platforma@example.test'), '/admin/aviza')
  await expect(page.getByRole('heading', { level: 1, name: 'Avíza' })).toBeVisible()
  await expect(
    page
      .getByRole('table', { name: 'Avíza podle organizací' })
      .getByRole('row')
      .filter({ has: page.getByRole('cell', { name: `Pilot ${demo.ns}`, exact: true }) }),
  ).toBeVisible()

  const rejected = page.getByRole('table', { name: 'Odmítnutá avíza' })
  // Fresh namespaces of other tests start with this one: match the whole organization cell.
  const row = rejected
    .getByRole('row')
    .filter({ has: page.getByRole('cell', { name: `Pilot ${demo.ns}`, exact: true }) })
  await expect(row).toContainText(`Akce tydne ${demo.ns}`)
  await expect(row).toContainText('není avízo podporované banky')
  await expectAccessible(page)

  await row.getByRole('button', { name: 'Zdroj' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('osobní a bankovní údaje')
  await dialog.getByRole('button', { name: 'Zobrazit zdroj' }).click()
  await expect(dialog.getByLabel('Původní e-mail')).toContainText('Syntetický e-mail')
  await page.keyboard.press('Escape')

  // Still not a notice: it stays refused, and the attempt is audited.
  await row.getByRole('button', { name: 'Zpracovat znovu' }).click()
  await expect(page.getByText(/Avízo se znovu nepodařilo zpracovat/)).toBeVisible()
  await expect(row).toBeVisible()

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of ['Zobrazení zdroje avíza', 'Opakované zpracování avíza'])
    await expect(
      audit
        .getByRole('row')
        .filter({ hasText: action })
        .filter({ has: page.getByRole('cell', { name: `Pilot ${demo.ns}`, exact: true }) })
        .first(),
    ).toBeVisible()
})

test('administrace: systém – verze a plánované úlohy', async ({ page, demo }) => {
  await signIn(page, demo.email('platforma@example.test'), '/admin/system')
  await expect(page.getByRole('heading', { level: 1, name: 'Systém' })).toBeVisible()
  await expect(page.getByText('Vývojová verze (bez nasazeného commitu).')).toBeVisible()
  const tasks = page.getByRole('table', { name: 'Plánované úlohy' })
  for (const [label, every] of [
    ['Vystavení předpisů', 'každou hodinu'],
    ['Upomínky dlužníkům', 'každou hodinu'],
    ['Stahování bankovních avíz', 'každou minutu'],
  ])
    await expect(tasks.getByRole('row').filter({ hasText: label })).toContainText(every)
  await expectAccessible(page)
})

test('hledání: pomalejší starší odpověď nepřepíše výsledek (#116)', async ({ page, demo }) => {
  // The first, unfiltered list answers late, after the search: the page must keep the search result.
  await page.route(/\/api\/admin\/users\/\?q=$/, async (route) => {
    const response = await route.fetch()
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.fulfill({ response })
  })
  await signIn(page, demo.email('platforma@example.test'), '/admin/uzivatele')
  await page.getByLabel('Hledat podle e-mailu nebo jména').fill(demo.manager)
  const rows = page.getByRole('table', { name: 'Uživatelé' }).getByRole('row')
  await expect(rows).toHaveCount(2)
  await page.waitForTimeout(2000) // The delayed answer has arrived by now.
  await expect(rows).toHaveCount(2)
})

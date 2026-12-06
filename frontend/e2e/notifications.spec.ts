import { expect, expectAccessible, openOrganizationMenu, signIn, test } from './fixtures'

test('upomínky: vypnuté ve výchozím stavu, po zapnutí odejdou samy a jsou v odeslaných e-mailech', async ({
  page,
  freshDemo,
}, testInfo) => {
  await signIn(page, freshDemo.manager)
  await openOrganizationMenu(page, testInfo)
  await page.getByRole('menuitem', { name: 'Upozornění a e-maily' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Upozornění a e-maily' })).toBeVisible()
  const reminders = page.getByRole('region', { name: 'Upomínky', exact: true })
  await expect(reminders).toContainText('Upomínky jsou vypnuté.')
  await expect(reminders.getByRole('button')).toHaveCount(0)

  // The owner switches them on; Byt 1C owes 7 000 Kč since October, so its reminder goes out.
  const switchOn = page.getByRole('checkbox', { name: 'Upomínky dlužníkům' })
  await expect(switchOn).not.toBeChecked()
  await switchOn.click()
  await expect(page.getByRole('status')).toContainText('Upomínky dlužníkům: zapnuto.')
  await expect(page.getByLabel('Poslat upomínku po (dnech po splatnosti)')).toHaveValue('7')
  await expectAccessible(page)
  await reminders.getByRole('button', { name: 'Odeslat upomínky teď' }).click()
  await expect(page.getByRole('status')).toContainText('Odeslané upomínky: 1.')
  await expect(reminders).toContainText('Žádná upomínka nečeká.')
  const log = page.getByRole('table', { name: 'Odeslané e-maily' })
  const sent = log.getByRole('row').filter({ hasText: 'Upomínka' })
  await expect(sent).toContainText(freshDemo.email('tereza.mala@example.test'))
  await expect(sent).toContainText('Odesláno')

  // The same debt gets no second reminder before the repeat interval.
  await reminders.getByRole('button', { name: 'Odeslat upomínky teď' }).click()
  await expect(page.getByRole('status')).toContainText('žádná upomínka neodešla')

  // The lease keeps the history.
  await log.getByRole('link', { name: /Byt 1C/ }).click()
  await expect(page.getByRole('region', { name: 'Upomínky' })).toContainText('Odesláno')
  await page.goBack()

  // Own e-mails are each person's choice.
  const mine = page.getByRole('region', { name: 'Moje upozornění' })
  await mine.getByRole('checkbox', { name: 'Platba připsána automaticky' }).click()
  await expect(page.getByRole('status')).toContainText('Platba připsána automaticky: zapnuto.')
  await expect(mine.getByRole('checkbox', { name: 'Platba připsána automaticky' })).toBeChecked()
})

test('nájemník si v portálu vypne potvrzení platby, mimořádný předpis chodí vždy', async ({
  page,
  browser,
  freshDemo,
}) => {
  await signIn(page, freshDemo.manager, '/organizace/upozorneni')
  const tenantMails = page.getByRole('region', { name: 'E-maily nájemníkům' })
  // Nobody can switch off the extra charge e-mail (6. 12. 2026).
  await expect(tenantMails).toContainText('Mimořádný předpis (jednorázový předpis nebo počáteční dluh) chodí vždy')
  await expect(tenantMails.getByRole('checkbox', { name: /mimořádný předpis/i })).toHaveCount(0)

  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), `/portal/${freshDemo.lease_2b}#upozorneni`)
  const panel = tenant.getByRole('region', { name: 'Upozornění e-mailem' })
  await expect(panel).toBeInViewport() // The link from e-mails scrolls to the settings.
  await expect(panel.getByRole('checkbox')).toHaveCount(1) // Only „Platba přijata“ can be switched off.
  const received = panel.getByRole('checkbox', { name: 'Platba přijata' })
  await expect(received).toBeChecked()
  await received.click()
  await expect(received).not.toBeChecked()
  await expectAccessible(tenant)
  await context.close()

  await page.goto(`/najemnici/${freshDemo.tenant_jana}`)
  await expect(page.getByText('Vypnuté e-maily: platba přijata')).toBeVisible()
})

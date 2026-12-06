import { expect, expectAccessible, openOrganizationMenu, signIn, test } from './fixtures'

test('upomínky: návrh, přehled, schválení a záznam v odeslaných e-mailech', async ({ page, freshDemo }, testInfo) => {
  await signIn(page, freshDemo.manager)
  await openOrganizationMenu(page, testInfo)
  await page.getByRole('menuitem', { name: 'Upozornění a e-maily' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Upozornění a e-maily' })).toBeVisible()
  const reminders = page.getByRole('region', { name: 'Upomínky ke schválení' })
  await expect(reminders).toContainText('Žádná upomínka nečeká na schválení.')

  // Byt 1C owes 7 000 Kč since October: the check proposes a reminder, nothing is sent yet.
  await reminders.getByRole('button', { name: 'Zkontrolovat dlužníky teď' }).click()
  await expect(page.getByRole('status')).toContainText('Navržené upomínky: 1.')
  const proposal = reminders.getByRole('listitem').filter({ hasText: 'Byt 1C' })
  await expect(proposal).toContainText('7 000 Kč')
  await expect(proposal).toContainText('Ke schválení')
  await expect(page.getByRole('region', { name: 'Odeslané e-maily' })).toContainText('Zatím žádný e-mail.')
  await expectAccessible(page)

  // The overview points to it.
  await page.goto('/prehled')
  const row = page
    .getByRole('table', { name: 'K vyřízení' })
    .getByRole('row')
    .filter({ hasText: 'Upomínka ke schválení' })
  await expect(row).toContainText('Byt 1C')
  await row.getByRole('link', { name: 'Vyřídit upomínku' }).click()

  await proposal.getByRole('button', { name: 'Odeslat upomínku' }).click()
  await expect(page.getByRole('status')).toContainText(
    `Upomínka odešla na ${freshDemo.email('tereza.mala@example.test')}.`,
  )
  await expect(reminders).toContainText('Žádná upomínka nečeká na schválení.')
  const log = page.getByRole('table', { name: 'Odeslané e-maily' })
  await expect(log.getByRole('row').filter({ hasText: 'Upomínka' })).toContainText('Odesláno')

  // The lease keeps the history.
  await log.getByRole('link', { name: /Byt 1C/ }).click()
  await expect(page.getByRole('region', { name: 'Upomínky' })).toContainText('Odesláno')
  await page.goBack()

  // The same debt is not proposed again before the repeat interval.
  await reminders.getByRole('button', { name: 'Zkontrolovat dlužníky teď' }).click()
  await expect(page.getByRole('status')).toContainText('Žádná nová upomínka')

  // Own e-mails are each person's choice.
  const mine = page.getByRole('region', { name: 'Moje upozornění' })
  await mine.getByRole('checkbox', { name: 'Platba připsána automaticky' }).click()
  await expect(page.getByRole('status')).toContainText('Platba připsána automaticky: zapnuto.')
  await expect(mine.getByRole('checkbox', { name: 'Platba připsána automaticky' })).toBeChecked()
})

test('nájemník si v portálu vypne e-maily, které organizace posílá', async ({ page, browser, freshDemo }) => {
  await signIn(page, freshDemo.manager, '/organizace/upozorneni')
  const tenantMails = page.getByRole('region', { name: 'E-maily nájemníkům' })
  await tenantMails.getByRole('checkbox', { name: 'Nový mimořádný předpis' }).click()
  await expect(page.getByRole('status')).toContainText('Nový mimořádný předpis: vypnuto.')

  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), `/portal/${freshDemo.lease_2b}#upozorneni`)
  const panel = tenant.getByRole('region', { name: 'Upozornění e-mailem' })
  await expect(panel).toBeInViewport() // The link from e-mails scrolls to the settings.
  await expect(panel.getByRole('checkbox')).toHaveCount(1) // The switched-off kind is not offered.
  const received = panel.getByRole('checkbox', { name: 'Platba přijata' })
  await expect(received).toBeChecked()
  await received.click()
  await expect(received).not.toBeChecked()
  await expectAccessible(tenant)
  await context.close()

  await page.goto(`/najemnici/${freshDemo.tenant_jana}`)
  await expect(page.getByText('Vypnuté e-maily: platba přijata')).toBeVisible()
})

import { expect, expectAccessible, signIn, test } from './fixtures'
import { notice } from './notice'

test('jistota: zadání, přehled, portál nájemníka, přijetí a vrácení', async ({ page, browser, freshDemo }) => {
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  const panel = page.getByRole('region', { name: 'Jistota' })
  await expect(panel).toContainText('Smlouva nemá jistotu.')
  await panel.getByRole('button', { name: 'Zadat jistotu' }).click()
  await panel.getByLabel('Výše jistoty (Kč)').fill('0')
  await panel.getByRole('button', { name: 'Uložit' }).click()
  await expect(panel.getByText('Zadejte kladnou částku')).toBeVisible()
  await panel.getByLabel('Výše jistoty (Kč)').fill('50 000')
  await panel.getByLabel('Splatnost').fill('2026-01-15')
  await panel.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByRole('status')).toContainText('Jistota 50 000 Kč je zadaná.')
  await expect(panel).toContainText('Po splatnosti')
  await expect(panel).toContainText('15. 1. 2026')
  await expectAccessible(page)

  // The overview lists the unpaid deposit.
  await page.goto('/prehled')
  await expect(page.getByRole('table', { name: 'K vyřízení' })).toContainText(/Jistota po splatnosti \d+ dn/)

  // The tenant sees it in the portal with its own QR payment.
  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), '/')
  const portal = tenant.getByRole('region', { name: 'Jistota' })
  await expect(portal).toContainText('50 000')
  await expect(portal).toContainText('K úhradě do 15. 1. 2026')
  await portal.getByRole('button', { name: 'Zaplatit jistotu' }).click()
  const pay = tenant.getByRole('dialog', { name: 'Zaplatit jistotu' })
  await expect(pay.getByRole('img', { name: 'QR platba na jistotu' })).toBeVisible()
  await expect(pay).toContainText('50 000')
  await expectAccessible(tenant)
  await context.close()

  // Received, then returned with a deduction that needs a reason.
  await page.goto(`/smlouvy/${freshDemo.lease_2b}`)
  await panel.getByRole('button', { name: 'Jistota přijata' }).click()
  await panel.getByLabel('Datum přijetí').fill('2026-01-14')
  await panel.getByRole('button', { name: 'Zapsat přijetí' }).click()
  await expect(panel).toContainText('Přijata')
  await expect(panel).toContainText('14. 1. 2026')
  await expect(panel.getByRole('button', { name: 'Smazat jistotu' })).toHaveCount(0)
  await panel.getByRole('button', { name: 'Vrátit jistotu' }).click()
  await panel.getByLabel('Vrácená částka (Kč)').fill('42 000')
  await panel.getByRole('button', { name: 'Zapsat vrácení' }).click()
  await expect(panel.getByText('Uveďte, proč se vrací méně')).toBeVisible()
  await expectAccessible(page)
  await panel.getByLabel(/Proč se vrací méně/).fill('Oprava podlahy')
  await panel.getByRole('button', { name: 'Zapsat vrácení' }).click()
  await expect(page.getByRole('status')).toContainText('Vrácení jistoty 42 000 Kč je zapsané.')
  await expect(panel).toContainText('Oprava podlahy')
  await expect(panel).toContainText('Vrácena')
})

test('platbu z avíza jde ve frontě zapsat jako jistotu a zase zrušit', async ({ page, freshDemo }) => {
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  const panel = page.getByRole('region', { name: 'Jistota' })
  await panel.getByRole('button', { name: 'Zadat jistotu' }).click()
  await panel.getByLabel('Výše jistoty (Kč)').fill('28 000')
  await panel.getByRole('button', { name: 'Uložit' }).click()
  await expect(panel.getByRole('button', { name: 'Jistota přijata' })).toBeVisible()

  await page.goto('/platby')
  const file = { name: 'avizo.eml', mimeType: 'message/rfc822', buffer: Buffer.from(notice('900000000077')) }
  await page.locator('#notice-upload').setInputFiles(file)
  const queue = page.getByRole('region', { name: 'Ke kontrole' })
  const item = queue.getByRole('listitem').filter({ hasText: 'Jana Nováková' })
  await item.getByLabel('Smlouva').selectOption({ label: 'Byt 2B (Jana Nováková)' })
  await item.getByRole('button', { name: 'Zapsat jako jistotu' }).click()
  await expect(page.getByText(/je zapsaná jako jistota ke smlouvě Byt 2B/)).toBeVisible()
  const done = page.getByRole('region', { name: 'Vyřízené' })
  await expect(done).toContainText('Jistota · Byt 2B (Jana Nováková)')
  await expectAccessible(page)

  await done.getByRole('link', { name: 'Byt 2B (Jana Nováková)' }).click()
  await expect(panel).toContainText('Přijata')
  await expect(panel).toContainText('5. 12. 2026 · z banky')
  // Rent is untouched: the deposit is not a payment.
  await expect(page.getByText('Přeplatek', { exact: true })).toHaveCount(0)

  await page.goto('/platby')
  await done.getByRole('button', { name: /Zrušit přiřazení platby/ }).click()
  await expect(item).toContainText('Přijetí jistoty ke smlouvě Byt 2B (Jana Nováková) je zrušené')
  await page.goto(`/smlouvy/${freshDemo.lease_2b}`)
  await expect(panel.getByRole('button', { name: 'Jistota přijata' })).toBeVisible()
})

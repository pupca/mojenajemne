/* Administrace → předpisy a platby smlouvy (#122): fixes with a balance from the server. */
import { expect, expectAccessible, signIn, test } from './fixtures'

test('administrace: oprava předpisů a plateb smlouvy', async ({ page, freshDemo: demo }) => {
  const leaseUrl = `/admin/organizace/${demo.pilot}/smlouvy/${demo.lease_2b}`
  const apiUrl = `/api/admin/organizations/${demo.pilot}/leases/${demo.lease_2b}/`
  const balance = async () => ((await (await page.request.get(apiUrl)).json()).balance.balance as number) / 100
  await signIn(page, demo.email('platforma@example.test'), leaseUrl)
  await expect(page.getByRole('heading', { level: 1, name: /^Byt 2B · Jana Nováková/ })).toBeVisible()
  // Issue this month from the items; repeating is safe.
  await page.getByRole('button', { name: 'Vystavit', exact: true }).click()
  await expect(page.getByText(/vystaveno předpisů: \d+\.$/)).toBeVisible()
  await page.getByRole('button', { name: 'Vystavit', exact: true }).click()
  await expect(page.getByText(/nebylo co vystavit, předpisy už existují\.$/)).toBeVisible()
  const start = await balance()

  // Charges: add, edit, delete.
  await page.getByRole('button', { name: 'Nový předpis' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel('Popis').fill('Oprava kohoutku')
  await dialog.getByLabel('Částka (Kč)').fill('1 200')
  await dialog.getByRole('button', { name: 'Uložit předpis' }).click()
  await expect(page.getByText('Předpis Oprava kohoutku je přidaný.')).toBeVisible()
  const charges = page.getByRole('table', { name: 'Předpisy smlouvy' })
  await expect(charges).toContainText('Oprava kohoutku')
  expect(await balance()).toBe(start + 1200)
  await expectAccessible(page)

  await charges.getByRole('button', { name: /^Upravit předpis Oprava kohoutku/ }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Částka (Kč)').fill('1 500')
  await dialog.getByRole('button', { name: 'Uložit předpis' }).click()
  await expect(page.getByText('Předpis Oprava kohoutku je uložený.')).toBeVisible()
  expect(await balance()).toBe(start + 1500)
  await charges.getByRole('button', { name: /^Upravit předpis Oprava kohoutku/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat předpis' }).click()
  await expect(page.getByText('Předpis Oprava kohoutku je smazaný.')).toBeVisible()
  await expect(charges.getByText('Oprava kohoutku')).toHaveCount(0)
  expect(await balance()).toBe(start)

  // Payments: record, storno (with a reason), undo, delete.
  await page.getByRole('button', { name: 'Zapsat platbu' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Částka (Kč)').fill('2 000')
  await dialog.getByLabel('Poznámka').fill('Hotově')
  await dialog.getByRole('button', { name: 'Uložit platbu' }).click()
  await expect(page.getByText(/^Platba 2\s000\sKč je zapsaná\.$/)).toBeVisible()
  expect(await balance()).toBe(start - 2000)

  const payments = page.getByRole('table', { name: 'Platby smlouvy' })
  const ours = payments.getByRole('row').filter({ hasText: 'Hotově' })
  await ours.getByRole('button', { name: /^Upravit platbu/ }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Stornovat' }).click()
  await expect(dialog.getByText('Uveď důvod storna.')).toBeVisible()
  await dialog.getByLabel('Důvod storna').fill('Zapsáno omylem')
  await dialog.getByRole('button', { name: 'Stornovat' }).click()
  await expect(page.getByText('Platba je stornovaná.')).toBeVisible()
  await expect(ours).toContainText('Stornováno')
  expect(await balance()).toBe(start)

  await ours.getByRole('button', { name: /^Upravit platbu/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Zrušit storno' }).click()
  await expect(page.getByText('Storno platby je zrušené.')).toBeVisible()
  expect(await balance()).toBe(start - 2000)
  await ours.getByRole('button', { name: /^Upravit platbu/ }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Smazat platbu' }).click()
  await expect(page.getByText('Platba je smazaná.')).toBeVisible()
  await expect(ours).toHaveCount(0)
  expect(await balance()).toBe(start)

  await page.goto('/admin/audit')
  const audit = page.getByRole('table', { name: 'Audit' })
  for (const action of ['Úprava předpisu', 'Úprava platby'])
    await expect(audit.getByRole('row').filter({ hasText: action }).first()).toBeVisible()
})

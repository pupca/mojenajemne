import { expect, expectAccessible, signIn, test } from './fixtures'
import { notice } from './notice'

test('správce nahraje avízo, ověří ho a zapíše platbu ke smlouvě', async ({ page, freshDemo }) => {
  await signIn(page, freshDemo.manager, '/platby')
  await expect(page.getByRole('heading', { name: 'Platby a banka', level: 1 })).toBeVisible()
  const inbound = page.getByRole('region', { name: 'Adresa pro avíza' })
  await expect(inbound).toContainText(/@avize\.localhost/)
  await expect(inbound).toContainText('19-2000145399/0800')
  await expect(page.getByRole('region', { name: 'Ke kontrole' })).toContainText('Všechny platby jsou vyřízené.')

  const file = { name: 'avizo.eml', mimeType: 'message/rfc822', buffer: Buffer.from(notice('900000000001')) }
  await page.locator('#notice-upload').setInputFiles(file)
  await expect(page.getByText('Avízo je načtené: Jana Nováková')).toBeVisible()
  const queue = page.getByRole('region', { name: 'Ke kontrole' })
  const item = queue.getByRole('listitem').filter({ hasText: 'Jana Nováková' })
  await expect(item).toContainText('Neověřené')
  await expect(item).toContainText('nemá platný podpis banky')
  await expectAccessible(page)

  // The same notice again creates nothing new.
  await page.locator('#notice-upload').setInputFiles(file)
  await expect(page.getByText('Toto avízo už bylo načtené dřív')).toBeVisible()
  await expect(queue.getByRole('listitem')).toHaveCount(1)

  // Not related, then back, then recorded to the chosen lease.
  await item.getByRole('button', { name: 'Nesouvisí s nájmem' }).click()
  await expect(page.getByText(/označená jako nesouvisející/)).toBeVisible()
  const done = page.getByRole('region', { name: 'Vyřízené' })
  await done.getByRole('button', { name: 'Vrátit ke kontrole' }).click()
  await expect(page.getByText('Platba je zpět ke kontrole.')).toBeVisible()
  await item.getByLabel('Smlouva').selectOption({ label: 'Byt 2B (Jana Nováková)' })
  await item.getByRole('button', { name: 'Zapsat k vybrané' }).click()
  await expect(page.getByText(/je zapsaná ke smlouvě Byt 2B \(Jana Nováková\)/)).toBeVisible()
  await expect(queue).toContainText('Všechny platby jsou vyřízené.')

  // A matched payment can be taken back: the payment is cancelled and the notice waits again.
  await done.getByRole('button', { name: /Zrušit přiřazení platby/ }).click()
  await expect(page.getByText(/je zrušené, platba čeká ke kontrole/)).toBeVisible()
  await expect(item).toContainText('je zrušené. Vyberte jinou smlouvu')
  await expectAccessible(page)
  await item.getByLabel('Smlouva').selectOption({ label: 'Byt 2B (Jana Nováková)' })
  await item.getByRole('button', { name: 'Zapsat k vybrané' }).click()
  await expect(queue).toContainText('Všechny platby jsou vyřízené.')

  await done.getByRole('link', { name: 'Byt 2B (Jana Nováková)' }).click()
  // Byt 2B has no charges in the demo, so the payment shows as credit.
  await expect(page.getByRole('heading', { name: 'Byt 2B', level: 1 })).toBeVisible()
  await expect(page.getByText('Přeplatek', { exact: true })).toBeVisible()
  await expect(page.getByRole('main')).toContainText('28 000')
})

test('frontu Ke kontrole jde vyřídit najednou (#135)', async ({ page, freshDemo }) => {
  await signIn(page, freshDemo.manager, '/platby')
  const queue = page.getByRole('region', { name: 'Ke kontrole' })
  await expect(queue).toContainText('Všechny platby jsou vyřízené.')
  for (const ref of ['900000000011', '900000000012']) {
    const buffer = Buffer.from(notice(ref))
    await page.locator('#notice-upload').setInputFiles({ name: `${ref}.eml`, mimeType: 'message/rfc822', buffer })
    await expect(page.getByText('Avízo je načtené')).toBeVisible()
  }
  await expect(queue.getByRole('listitem')).toHaveCount(2)
  await queue.getByRole('button', { name: 'Označit vše jako nesouvisející' }).click()
  await expect(queue).toContainText('Všechny platby ve frontě (2) označíme jako nesouvisející')
  await expectAccessible(page)
  await queue.getByRole('button', { name: 'Zpět' }).click()
  await expect(queue.getByRole('listitem')).toHaveCount(2)
  await queue.getByRole('button', { name: 'Označit vše jako nesouvisející' }).click()
  await queue.getByRole('button', { name: 'Označit vše', exact: true }).click()
  await expect(page.getByText('2 platby jsou označené jako nesouvisející s nájmem.')).toBeVisible()
  await expect(queue).toContainText('Všechny platby jsou vyřízené.')
  await expect(
    page.getByRole('region', { name: 'Vyřízené' }).getByRole('button', { name: 'Vrátit ke kontrole' }),
  ).toHaveCount(2)
})

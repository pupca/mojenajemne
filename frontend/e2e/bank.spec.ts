import { expect, expectAccessible, signIn, test } from './fixtures'

/** A synthetic Air Bank notice (real layout, made-up data). Unsigned, so the app must not trust it. */
function notice(ref: string, amount = '28 000,00') {
  return [
    'Date: Sat, 5 Dec 2026 21:09:02 +0100',
    'To: test@avize.localhost',
    'From: Air Bank<info@airbank.cz>',
    'Subject: =?utf-8?B?' + Buffer.from('Zvýšení zůstatku na účtu Běžný účet').toString('base64') + '?=',
    `Message-ID: <e2e-${ref}@localhost.localdomain>`,
    'MIME-Version: 1.0',
    'Content-Transfer-Encoding: 8bit',
    'Content-Type: text/plain; charset="utf-8"',
    '',
    'Dobrý den,',
    '',
    `zůstatek na účtu Běžný účet číslo 19-2000145399/0800 se zvýšil o částku ${amount} CZK.`,
    '',
    'Příchozí úhrada z účtu Jana Nováková číslo 2000145399/0300',
    `Částka: ${amount} CZK`,
    'Datum zaúčtování: 05.12.2026',
    'Variabilní symbol: 2026002',
    `Kód transakce: ${ref}`,
    '',
  ].join('\r\n')
}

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

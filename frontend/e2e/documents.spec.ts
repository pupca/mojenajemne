import AxeBuilder from '@axe-core/playwright'
import { type Page } from '@playwright/test'
import { expect, signIn, test, unique } from './fixtures'


async function expectAccessible(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([])
}

const PDF = Buffer.from('%PDF-1.7\n% synthetic test document\n%%EOF\n')

test('správce nahraje dokument ke smlouvě, zveřejní ho, stáhne a smaže', async ({ page, demo }, testInfo) => {
  // Both projects share one database, so each uses its own file name.
  const title = `Předávací protokol ${unique(testInfo)}`
  await signIn(page, demo.manager)
  await expect(page.getByRole('link', { name: 'Dokumenty' })).toHaveCount(0)

  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  await expect(upload.getByText('Vyberte aspoň jeden soubor.')).toBeVisible()
  await upload.getByLabel('Typ').selectOption('handover')
  await upload.getByLabel('Soubory').setInputFiles([
    { name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF },
    { name: 'podvrh.pdf', mimeType: 'application/pdf', buffer: Buffer.from('<html></html>') },
  ])
  // Visible to the tenant by default (#72); this one starts hidden.
  await expect(upload.getByLabel('Zveřejnit nájemníkovi v portálu')).toBeChecked()
  await upload.getByLabel('Zveřejnit nájemníkovi v portálu').uncheck()
  await expectAccessible(page)
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  // The failed file stays in the dialog, the good one is already in the table.
  await expect(upload.getByText('podvrh.pdf: Obsah souboru neodpovídá jeho příponě.')).toBeVisible()
  await upload.getByRole('button', { name: 'Zrušit' }).click()
  await expect(panel.getByText('Nahráno 1 dokument.')).toBeVisible()

  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Předávací protokol')
  await expect(item).toContainText('Nevidí')
  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  const href = await page.getByRole('menuitem', { name: 'Stáhnout' }).getAttribute('href')
  await page.keyboard.press('Escape')
  const download = await page.request.get(href!)
  expect(download.status()).toBe(200)
  expect(await download.body()).toEqual(PDF)

  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await page.getByRole('menuitem', { name: 'Zveřejnit nájemníkovi' }).click()
  await expect(panel.getByText(`${title} uvidí nájemník v portálu.`)).toBeVisible()
  await expectAccessible(page)

  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await page.getByRole('menuitem', { name: 'Smazat' }).click()
  await page.getByRole('button', { name: 'Smazat dokument' }).click()
  await expect(panel.getByText(`Dokument ${title} je smazaný.`)).toBeVisible()
  await expect(item).toHaveCount(0)
  expect((await page.request.get(href!)).status()).toBe(404)
})

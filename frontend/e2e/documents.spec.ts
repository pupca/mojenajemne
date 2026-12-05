import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page) {
  await page.goto('/')
  await page.getByLabel('E-mail').fill('spravce@pilot.test')
  await page.getByLabel('Heslo').fill('demo-heslo-2026')
  await page.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Přehled', level: 1 })).toBeVisible()
}

async function expectAccessible(page: Page) {
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze()
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([])
}

const PDF = Buffer.from('%PDF-1.7\n% synthetic test document\n%%EOF\n')

test('správce nahraje dokument ke smlouvě, zveřejní ho, stáhne a smaže', async ({ page }, testInfo) => {
  // Both projects share one database, so each uses its own file name.
  const title = `Předávací protokol ${testInfo.project.name}`
  await login(page)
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
  await expectAccessible(page)
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  // The failed file stays in the dialog, the good one is already in the table.
  await expect(upload.getByText('podvrh.pdf: Obsah souboru neodpovídá jeho příponě.')).toBeVisible()
  await upload.getByRole('button', { name: 'Zrušit' }).click()
  await expect(panel.getByText('Nahráno 1 dokument.')).toBeVisible()

  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Předávací protokol')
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

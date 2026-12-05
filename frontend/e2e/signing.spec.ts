import fs from 'node:fs'
import path from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// The dev backend writes e-mails as files here (EMAIL_BACKEND filebased, see README).
const MAIL_DIR = path.resolve(import.meta.dirname, '../../backend/.mail')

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
  expect(results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target).join(', ')})`)).toEqual([])
}

/** Newest captured e-mail that contains `marker` and matches `pattern`. */
async function mailMatch(marker: string, pattern: RegExp, since: number): Promise<string> {
  let found = ''
  await expect
    .poll(() => {
      const files = fs.existsSync(MAIL_DIR)
        ? fs
            .readdirSync(MAIL_DIR)
            .map((name) => path.join(MAIL_DIR, name))
            .filter((file) => fs.statSync(file).mtimeMs >= since)
            .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)
        : []
      for (const file of files) {
        const text = fs.readFileSync(file, 'utf8')
        const match = text.includes(marker) && text.match(pattern)
        if (match) return (found = match[1])
      }
      return ''
    })
    .not.toBe('')
  return found
}

/** A small but valid one-page PDF (the signed copy appends a page, so it must parse). */
function syntheticPdf(text: string): Buffer {
  const stream = `BT /F1 18 Tf 72 760 Td (${text}) Tj ET`
  const objects = [
    '<</Type/Catalog/Pages 2 0 R>>',
    '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    `<</Length ${stream.length}>>\nstream\n${stream}\nendstream`,
    '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>',
  ]
  let out = '%PDF-1.4\n'
  const offsets = objects.map((body, i) => {
    const offset = out.length
    out += `${i + 1} 0 obj\n${body}\nendobj\n`
    return offset
  })
  const xref = out.length
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  out += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')
  out += `trailer\n<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF\n`
  return Buffer.from(out, 'latin1')
}

const PDF = syntheticPdf('Synthetic contract for signing')

test('nájemník podepíše smlouvu kódem z e-mailu a pronajímatel v aplikaci', async ({ page, browser }, testInfo) => {
  const title = `Smlouva k podpisu ${testInfo.project.name}`
  const since = Date.now() - 1000
  await login(page)
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Soubory').setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  await expect(upload).toBeHidden()
  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Bez podpisu')

  // Everything about the document is in its dialog.
  await item.getByRole('button', { name: title, exact: true }).click()
  const dialog = page.getByRole('dialog', { name: title })
  await expect(dialog).toContainText('Dokument zatím není podepsaný.')
  await dialog.getByRole('button', { name: 'Vyžádat podpis' }).click()
  await expect(dialog).toContainText('Tereza Malá')
  await expect(dialog.getByLabel('Podepíšu i já jako pronajímatel')).toBeChecked()
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Odeslat k podpisu' }).click()
  await expect(dialog.getByText('Žádost o podpis je odeslaná na tereza.mala@example.test.')).toBeVisible()
  await expect(dialog).toContainText('Čeká na podpis · 0 z 2')
  await dialog.getByRole('button', { name: 'Zavřít' }).first().click()
  await expect(item).toContainText('Čeká na podpis · 0 z 2')

  // A locked document cannot be deleted.
  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await expect(page.getByRole('menuitem', { name: 'Smazat' })).toHaveCount(0)
  await page.keyboard.press('Escape')

  // The tenant opens the personal link in a fresh, logged-out context.
  const token = await mailMatch(title, /\/podpis\/([\w-]+)/, since)
  const tenantContext = await browser.newContext({ viewport: page.viewportSize() })
  const tenant = await tenantContext.newPage()
  await tenant.goto(new URL(`/podpis/${token}`, page.url()).href)
  await expect(tenant.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  await expect(tenant.getByRole('button', { name: /Poslat kód/ })).toBeDisabled()
  await tenant.getByLabel('Přečetl/a jsem dokument a souhlasím s ním.').check()
  await tenant.getByRole('button', { name: /Poslat kód/ }).click()
  await expect(tenant.getByText(/Kód jsme poslali na t•+@example\.test/)).toBeVisible()
  await expectAccessible(tenant)

  await tenant.getByLabel('Kód z e-mailu').fill('000000')
  const code = await mailMatch(title, /pro podpis dokumentu[^\n]*je (\d{6})\./, since)
  if (code !== '000000') {
    await tenant.getByRole('button', { name: 'Podepsat dokument' }).click()
    await expect(tenant.getByText('Kód nesouhlasí.')).toBeVisible()
  }
  await tenant.getByLabel('Kód z e-mailu').fill(code)
  await tenant.getByRole('button', { name: 'Podepsat dokument' }).click()
  await expect(tenant.getByText('Dokument jste podepsali. Čeká se ještě na podpis pronajímatele.')).toBeVisible()
  await tenantContext.close()

  await page.reload()
  await expect(item).toContainText('Čeká na podpis · 1 z 2')
  await item.getByRole('button', { name: title, exact: true }).click()
  await expect(dialog).toContainText('e-mailový kód')
  await dialog.getByRole('button', { name: 'Podepsat jako pronajímatel' }).click()
  await expect(dialog.getByText('Váš podpis je uložený.')).toBeVisible()
  await expect(dialog.getByText('Podepsáno', { exact: true }).first()).toBeVisible()
  await expectAccessible(page)

  // The signed copy: the original plus an audit page.
  const signedHref = await dialog.getByRole('link', { name: 'Stáhnout podepsané PDF' }).getAttribute('href')
  const signed = await (await page.request.get(signedHref!)).body()
  expect(signed.subarray(0, 5).toString()).toBe('%PDF-')
  expect(signed.length).toBeGreaterThan(PDF.length)
  expect((await page.request.get(new URL(`/api/sign/${token}/file/?signed=1`, page.url()).href)).status()).toBe(200)
  await dialog.getByRole('button', { name: 'Zavřít' }).first().click()
  await expect(item).toContainText('Podepsáno')
})

test('už podepsaný dokument se nahraje jako podepsaný a jde označit i dodatečně', async ({ page }, testInfo) => {
  const title = `Podepsaný sken ${testInfo.project.name}`
  await login(page)
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Soubory').setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  await upload.getByLabel('Dokumenty jsou už podepsané').check()
  await upload.getByLabel('Podepsáno dne (nepovinné)').fill('2026-08-28')
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  await expect(upload).toBeHidden()
  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Podepsáno mimo aplikaci')

  await item.getByRole('button', { name: title, exact: true }).click()
  const dialog = page.getByRole('dialog', { name: title })
  await expect(dialog).toContainText('28. 8. 2026')
  await expectAccessible(page)
  // A mistake: remove the mark, then mark it again with a note.
  await dialog.getByRole('button', { name: 'Zrušit označení' }).click()
  await expect(dialog.getByText('Označení podpisu je zrušené.')).toBeVisible()
  await dialog.getByRole('button', { name: 'Už je podepsaný' }).click()
  await dialog.getByLabel('Poznámka (nepovinné)').fill('Podepsáno při předání bytu')
  await dialog.getByRole('button', { name: 'Označit jako podepsaný' }).click()
  await expect(dialog.getByText('Dokument je označený jako podepsaný.')).toBeVisible()
  await expect(dialog).toContainText('Podepsáno při předání bytu')
  await expect(dialog).toContainText('Dřívější žádosti (1)')
  await expectAccessible(page)
})

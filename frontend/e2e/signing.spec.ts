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

const PDF = Buffer.from('%PDF-1.7\n% synthetic contract for signing\n%%EOF\n')

test('nájemník podepíše smlouvu kódem z e-mailu a pronajímatel v aplikaci', async ({ page, browser }, testInfo) => {
  const title = `Smlouva k podpisu ${testInfo.project.name}`
  const since = Date.now() - 1000
  await login(page)
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel
    .locator('#document-upload')
    .setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  const item = panel.getByRole('listitem').filter({ hasText: title })
  await expect(item).toBeVisible()

  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await page.getByRole('menuitem', { name: 'Vyžádat podpis' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Tereza Malá')
  await expect(dialog.getByLabel('Podepíšu i já jako pronajímatel')).toBeChecked()
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Odeslat k podpisu' }).click()
  await expect(panel.getByText('Žádost o podpis je odeslaná na tereza.mala@example.test.')).toBeVisible()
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
  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await page.getByRole('menuitem', { name: 'Podepsat jako pronajímatel' }).click()
  await expect(panel.getByText(`${title}: váš podpis je uložený.`)).toBeVisible()
  await expect(item).toContainText('Podepsáno')
  await expectAccessible(page)
})

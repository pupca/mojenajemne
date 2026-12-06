import fs from 'node:fs'
import path from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { type Page } from '@playwright/test'
import { expect, signIn, test, unique } from './fixtures'

import { MAIL_DIR } from './env'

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

const TENANT_PASSWORD = 'Pevne-heslo-2026'

/** Logs the tenant into the portal: from the invitation link the first time, else with the password. */
async function tenantLogin(tenant: Page, page: Page, title: string, since: number, email: string) {
  const mail = await mailMatch(title, /(\/heslo\/[\w-]+\/[\w-]+|\/portal\/[\da-f-]{36})/, since)
  if (mail.startsWith('/heslo/')) {
    await tenant.goto(new URL(mail, page.url()).href)
    await tenant.getByLabel('Nové heslo').fill(TENANT_PASSWORD)
    await tenant.getByLabel('Heslo znovu').fill(TENANT_PASSWORD)
    await tenant.getByRole('button', { name: 'Nastavit heslo a přihlásit se' }).click()
  } else {
    await tenant.goto(new URL('/', page.url()).href)
    await tenant.getByLabel('E-mail').fill(email)
    await tenant.getByLabel('Heslo').fill(TENANT_PASSWORD)
    await tenant.getByRole('button', { name: 'Přihlásit se', exact: true }).click()
  }
  await expect(tenant.getByRole('heading', { name: 'Byt 1C', level: 1 })).toBeVisible()
}

test('nájemník podepíše smlouvu v portálu a pronajímatel v aplikaci', async ({ page, browser, demo }, testInfo) => {
  const title = `Smlouva k podpisu ${unique(testInfo)}`
  const since = Date.now() - 1000
  await signIn(page, demo.manager)
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Soubory').setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  await expect(upload).toBeHidden()
  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Bez podpisu')

  // The table offers the request right in the row; the dialog opens on it.
  await item.getByRole('button', { name: `Vyžádat podpis: ${title}` }).click()
  const dialog = page.getByRole('dialog', { name: title })
  await expect(dialog).toContainText('nájemník Tereza Malá v portálu nájemníka')
  await expect(dialog.getByLabel('Podepsat hned za pronajímatele')).not.toBeChecked()
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Odeslat k podpisu' }).click()
  await expect(
    dialog.getByText(`Žádost o podpis je odeslaná na ${demo.email('tereza.mala@example.test')}.`),
  ).toBeVisible()
  await dialog.getByRole('button', { name: 'Zavřít' }).first().click()
  await expect(item).toContainText('Čeká na podpis · 0 z 2')
  await expect(item.getByRole('button', { name: `Vyžádat podpis: ${title}` })).toHaveCount(0)
  // While the tenant signs, the document stays visible to her (#72).
  await item.getByRole('button', { name: `Akce pro ${title}` }).click()
  await expect(page.getByRole('menuitem', { name: 'Skrýt půjde po podpisu' })).toBeDisabled()
  await page.keyboard.press('Escape')

  // The tenant logs into the portal (a fresh context, not the manager's session).
  const tenantContext = await browser.newContext({ viewport: page.viewportSize() })
  const tenant = await tenantContext.newPage()
  await tenantLogin(tenant, page, title, since, demo.email('tereza.mala@example.test'))
  const toSign = tenant.getByRole('region', { name: 'Čeká na váš podpis' })
  await expect(toSign).toContainText(title)
  await expectAccessible(tenant)
  await toSign
    .getByRole('listitem')
    .filter({ hasText: title })
    .getByRole('button', { name: 'Přečíst a podepsat' })
    .click()
  const sign = tenant.getByRole('dialog', { name: title })
  await expect(sign.getByRole('button', { name: 'Podepsat dokument' })).toBeDisabled()
  await sign.getByLabel('Přečetl/a jsem dokument a souhlasím s ním.').check()
  await expectAccessible(tenant)
  await sign.getByRole('button', { name: 'Podepsat dokument' }).click()
  await expect(tenant.getByText(`Dokument ${title} jste podepsali.`)).toBeVisible()
  await tenant.getByRole('navigation', { name: 'Části smlouvy' }).getByRole('link', { name: 'Dokumenty' }).click()
  await expect(tenant).toHaveURL(/\/dokumenty$/)
  const row = tenant.getByRole('list', { name: 'Dokumenty' }).getByRole('listitem').filter({ hasText: title })
  await expect(row).toContainText('Čeká na podpis pronajímatele')

  // Přehled lists the document waiting for the manager; the link opens its dialog.
  await page.goto('/prehled')
  const worklist = page.getByRole('table', { name: 'K vyřízení' })
  await expect(worklist.getByRole('row').filter({ hasText: title })).toContainText('Čeká na váš podpis')
  await expectAccessible(page)
  await worklist.getByRole('link', { name: `Podepsat: ${title}` }).click()
  await expect(dialog).toContainText('přihlášení do portálu nájemníka')
  await dialog.getByRole('button', { name: 'Podepsat jako pronajímatel' }).click()
  await expect(dialog.getByText('Váš podpis je uložený.')).toBeVisible()
  await expectAccessible(page)

  // Only the signed PDF can be downloaded now: original pages plus the signature pages.
  await expect(dialog.getByRole('link', { name: 'Stáhnout', exact: true })).toHaveCount(0)
  const signedHref = await dialog.getByRole('link', { name: 'Stáhnout podepsané PDF' }).getAttribute('href')
  const signed = await (await page.request.get(signedHref!)).body()
  expect(signed.subarray(0, 5).toString()).toBe('%PDF-')
  expect(signed.length).toBeGreaterThan(PDF.length)
  await dialog.getByRole('button', { name: 'Zavřít' }).first().click()
  await expect(item).toContainText('Podepsáno')

  await tenant.reload()
  await expect(row).toContainText('Podepsáno')
  const tenantHref = await row.getByRole('link', { name: `Stáhnout ${title}` }).getAttribute('href')
  expect(await (await tenant.request.get(tenantHref!)).body()).toEqual(signed)
  await tenantContext.close()
})

test('portál nájemnice: přehled, zaplatit, platby po měsících a dokumenty', async ({ page, demo }) => {
  await signIn(page, demo.email('jana.novakova@example.test'), '/')
  await expect(page.getByRole('heading', { name: 'Byt 2B', level: 1 })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Měsíční platba', level: 3 })).toBeVisible()
  // One button pays: what is overdue, the next payment, or with nothing to pay the monthly payment (#66), with the QR inside (#103).
  await page.getByRole('button', { name: /^Zaplatit( měsíční platbu)?$/ }).click()
  const pay = page.getByRole('dialog', { name: /^Zaplatit/ })
  await expect(
    pay.getByRole('img', { name: /^QR platba na (dlužnou částku|příští platbu|měsíční platbu)$/ }),
  ).toBeVisible()
  await expect(pay.getByRole('button', { name: 'Zkopírovat variabilní symbol' })).toBeVisible()
  await expectAccessible(page)
  await pay.getByRole('button', { name: 'Zavřít' }).first().click()

  const nav = page.getByRole('navigation', { name: 'Části smlouvy' })
  await nav.getByRole('link', { name: 'Platby' }).click()
  await expect(page).toHaveURL(/\/portal\/[\da-f-]{36}\/platby$/)
  // Charges exist only if an earlier test issued them; either way the section shows its state.
  await expect(page.getByRole('region', { name: 'Platby po měsících' })).toContainText(
    /Zatím žádné předpisy ani platby|Předepsáno|Bez předpisu/,
  )
  await expectAccessible(page)
  await nav.getByRole('link', { name: 'Dokumenty' }).click()
  await expect(page.getByRole('region', { name: 'Dokumenty' })).toBeVisible()
  await nav.getByRole('link', { name: 'Přehled' }).click()
  await expect(page.getByRole('region', { name: 'Váš pronajímatel' })).toBeVisible()
  // No manager pages for a tenant.
  await page.goto('/prehled')
  await expect(page).toHaveURL(/\/portal\/[\da-f-]{36}/)
})

// Own demo data: the count of Jana's documents stays exact.
test('portál stránkuje dokumenty po deseti', async ({ page, browser, freshDemo: demo }, testInfo) => {
  const id = unique(testInfo)
  await signIn(page, demo.manager)
  await page.goto('/najemnici')
  await page.getByRole('link', { name: 'Jana Nováková' }).click()
  await page.getByRole('link', { name: 'Smlouva a platby Byt 2B' }).click()
  await page.getByRole('region', { name: 'Dokumenty' }).getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Typ').selectOption('other')
  await upload.getByLabel('Soubory').setInputFiles(
    Array.from({ length: 11 }, (_, n) => ({
      name: `Příloha ${n} ${id}.pdf`,
      mimeType: 'application/pdf',
      buffer: PDF,
    })),
  )
  await upload.getByRole('button', { name: 'Nahrát', exact: true }).click()
  await expect(upload).toBeHidden()

  const tenantContext = await browser.newContext({ viewport: page.viewportSize() })
  const tenant = await tenantContext.newPage()
  await signIn(tenant, demo.email('jana.novakova@example.test'), `/portal/${demo.lease_2b}/dokumenty`)
  const docs = tenant.getByRole('region', { name: 'Dokumenty' })
  await expect(docs.getByRole('listitem')).toHaveCount(10)
  await expect(docs.getByText(`Příloha 10 ${id}`)).toBeVisible()
  const pager = docs.getByRole('navigation', { name: 'Stránky: Dokumenty' })
  await expect(pager.getByRole('button', { name: 'Novější: Dokumenty' })).toBeDisabled()
  await expectAccessible(tenant)
  await pager.getByRole('button', { name: 'Starší: Dokumenty' }).click()
  await expect(pager).toContainText('Strana 2 z 2')
  await expect(docs.getByRole('listitem')).toHaveCount(1)
  await expect(docs.getByText(`Příloha 0 ${id}`)).toBeVisible()
  await expect(pager.getByRole('button', { name: 'Starší: Dokumenty' })).toBeDisabled()
  await tenantContext.close()
})

test('správce nahraje dokument a rovnou vyžádá podpis', async ({ page, demo }, testInfo) => {
  const title = `Dodatek k podpisu ${unique(testInfo)}`
  await signIn(page, demo.manager)
  await page.getByRole('link', { name: 'Otevřít smlouvu: Byt 1C' }).first().click()
  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Soubory').setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  await upload.getByLabel('Vyžádat podpis od nájemníka').check()
  await expect(upload).toContainText('Tereza Malá v portálu nájemníka')
  // Pre-signed by the manager: only the tenant's signature remains.
  await upload.getByLabel('Podepsat hned za pronajímatele').check()
  await expectAccessible(page)
  await upload.getByRole('button', { name: 'Nahrát, podepsat a odeslat' }).click()
  await expect(upload).toBeHidden()
  await expect(
    panel.getByText(`Nahráno 1 dokument, podepsáno a odesláno k podpisu na ${demo.email('tereza.mala@example.test')}.`),
  ).toBeVisible()
  await expect(panel.getByRole('row').filter({ hasText: title })).toContainText('Čeká na podpis · 1 z 2')
  await page.goto('/prehled')
  const waiting = page.getByRole('table', { name: 'K vyřízení' }).getByRole('row').filter({ hasText: title })
  await expect(waiting).toContainText('Čeká na nájemníka')
  await expect(waiting.getByRole('link', { name: `Otevřít dokument: ${title}` }).first()).toBeVisible()
})

test('už podepsaný dokument se nahraje jako podepsaný a jde označit i dodatečně', async ({ page, demo }, testInfo) => {
  const title = `Podepsaný sken ${unique(testInfo)}`
  await signIn(page, demo.manager)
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

test('nájemnice podepíše v portálu za sebe i za dalšího nájemníka', async ({ page, browser, freshDemo }) => {
  // #80: co-tenants sign in the tenant's account, one after another.
  const title = 'Smlouva pro dva'
  await signIn(page, freshDemo.manager, `/smlouvy/${freshDemo.lease_2b}`)
  const terms = page.getByRole('region', { name: 'Smlouva a dodatky' })
  await terms.getByRole('button', { name: 'Přidat dalšího nájemníka' }).click()
  const people = page.getByRole('dialog', { name: 'Další nájemníci' })
  await people.getByRole('button', { name: 'Přidat dalšího nájemníka' }).click()
  await people.getByLabel('Další nájemník', { exact: true }).fill('Olena Hrubá')
  await people.getByRole('button', { name: 'Uložit' }).click()
  await expect(terms).toContainText('Další nájemníci: Olena Hrubá')

  const panel = page.getByRole('region', { name: 'Dokumenty' })
  await panel.getByRole('button', { name: 'Nahrát dokumenty' }).click()
  const upload = page.getByRole('dialog', { name: 'Nahrát dokumenty' })
  await upload.getByLabel('Soubory').setInputFiles([{ name: `${title}.pdf`, mimeType: 'application/pdf', buffer: PDF }])
  await upload.getByLabel('Vyžádat podpis od nájemníka').check()
  await expect(upload.getByLabel('Olena Hrubá')).toBeChecked()
  await expectAccessible(page)
  await upload.getByRole('button', { name: 'Nahrát a odeslat' }).click()
  await expect(upload).toBeHidden()
  const item = panel.getByRole('row').filter({ hasText: title })
  await expect(item).toContainText('Čeká na podpis · 0 z 3')

  const tenantContext = await browser.newContext({ viewport: page.viewportSize() })
  const tenant = await tenantContext.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), '/')
  await tenant
    .getByRole('region', { name: 'Čeká na váš podpis' })
    .getByRole('listitem')
    .filter({ hasText: title })
    .getByRole('button', { name: 'Přečíst a podepsat' })
    .click()
  const sign = tenant.getByRole('dialog', { name: title })
  await expect(sign).toContainText('Podepisuje: Jana Nováková')
  await sign.getByLabel('Přečetl/a jsem dokument a souhlasím s ním.').check()
  await sign.getByRole('button', { name: 'Podepsat dokument' }).click()
  // The dialog stays open for the co-tenant.
  await expect(sign).toContainText('Teď podepisuje další nájemník Olena Hrubá.')
  await expect(sign).toContainText('Podpis dalšího nájemníka: Olena Hrubá')
  await expect(sign.getByRole('button', { name: 'Podepsat za Olena Hrubá' })).toBeDisabled()
  await sign.getByLabel('Já, Olena Hrubá, jsem dokument přečetl/a a souhlasím s ním.').check()
  await expectAccessible(tenant)
  await sign.getByRole('button', { name: 'Podepsat za Olena Hrubá' }).click()
  await expect(sign).toBeHidden()
  await expect(tenant.getByText(`Olena Hrubá podepsal/a dokument ${title}.`)).toBeVisible()
  await tenant.getByRole('navigation', { name: 'Části smlouvy' }).getByRole('link', { name: 'Dokumenty' }).click()
  const row = tenant.getByRole('list', { name: 'Dokumenty' }).getByRole('listitem').filter({ hasText: title })
  await expect(row).toContainText('Čeká na podpis pronajímatele')
  await tenantContext.close()

  await page.reload()
  await expect(item).toContainText('Čeká na podpis · 2 z 3')
  await item.getByRole('button', { name: title, exact: true }).click()
  const dialog = page.getByRole('dialog', { name: title })
  await expect(dialog).toContainText('Další nájemník Olena Hrubá')
  await expect(dialog).toContainText('portál nájemníka, společný účet smlouvy')
})

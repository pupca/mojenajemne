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

/** A synthetic JPEG drawn in the browser: a coloured "room" with a window. */
async function syntheticJpeg(page: Page, color: string) {
  const dataUrl = await page.evaluate((fill) => {
    const canvas = document.createElement('canvas')
    canvas.width = 800
    canvas.height = 600
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = fill
    ctx.fillRect(0, 0, 800, 600)
    ctx.fillStyle = '#cfe3f0'
    ctx.fillRect(300, 120, 200, 220)
    return canvas.toDataURL('image/jpeg', 0.9)
  }, color)
  return Buffer.from(dataUrl.split(',')[1], 'base64')
}

test('správce založí nemovitost, doplní parametry a fotky a připraví inzerát', async ({ page, context }, testInfo) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  // Both projects share one database, so each creates its own property.
  const unit = `Byt 7C ${testInfo.project.name}`
  await login(page)

  await page.goto('/nemovitosti')
  await page.getByRole('button', { name: 'Nová nemovitost' }).click()
  await page.getByLabel('Název').fill(unit)
  await page.getByLabel('Adresa').fill('Pod Dvorem 12, Praha')
  await page.getByRole('dialog').getByRole('button', { name: 'Založit nemovitost' }).click()
  await expect(page.getByText(`Nemovitost ${unit} je založená.`)).toBeVisible()
  await page.getByRole('link', { name: unit, exact: true }).click()
  await expect(page.getByRole('heading', { name: unit, level: 1 })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Fotky' })).toContainText('Zatím žádné fotky')

  // Parameters for the listing; an invalid amount is caught before saving.
  await page.getByRole('button', { name: 'Upravit parametry' }).click()
  await page.getByLabel('Dispozice').fill('1+kk')
  await page.getByLabel('Plocha (m²)').fill('31,5')
  await page.getByLabel('Podlaží').fill('2')
  await page.getByLabel('Nájemné (Kč)').fill('osm tisíc')
  await page.getByLabel('Popis').fill('Světlý byt po rekonstrukci, okna do dvora.')
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Zadejte částku, například 18 500.')).toBeVisible()
  await page.getByLabel('Nájemné (Kč)').fill('12 900')
  await page.getByLabel('Zálohy (Kč)').fill('2 400')
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText('Parametry jsou uložené.')).toBeVisible()
  const params = page.getByRole('region', { name: 'Parametry a nabídka' })
  await expect(params).toContainText('1+kk')
  await expect(params).toContainText('31,5 m²')
  await expect(params).toContainText('12 900 Kč měsíčně')

  // Two photos uploaded at once; a non-image is rejected with a readable error.
  await page.locator('#photo-upload').setInputFiles([
    { name: 'obyvak.jpg', mimeType: 'image/jpeg', buffer: await syntheticJpeg(page, '#d9c8b4') },
    { name: 'pokoj.jpg', mimeType: 'image/jpeg', buffer: await syntheticJpeg(page, '#b4c8d9') },
    { name: 'smlouva.jpg', mimeType: 'image/jpeg', buffer: Buffer.from('not an image') },
  ])
  await expect(page.getByText('Nahráno 2 fotky.')).toBeVisible()
  await expect(page.getByText(/Některé fotky se nenahrály: smlouva\.jpg/)).toBeVisible()
  const photos = page.getByRole('region', { name: 'Fotky' })
  await expect(photos.getByRole('img')).toHaveCount(2)
  await expect(photos.getByText('Titulní')).toBeVisible()

  // The second photo becomes the cover.
  await page.getByRole('button', { name: 'Posunout fotku 2 dopředu' }).click()
  await expect(page.getByText('Titulní fotka je změněná.')).toBeVisible()
  await expectAccessible(page)

  // Listing: text from the server, editable, copied to the clipboard; photos as a ZIP.
  await page.getByRole('button', { name: 'Připravit inzerát' }).click()
  const text = page.getByLabel('Text inzerátu')
  // Amounts and units use non-breaking spaces (\s matches them) so they never wrap in a post.
  await expect(text).toHaveValue(/^Pronájem bytu 1\+kk, 31,5\sm² – /)
  await expect(text).toHaveValue(/Nájemné: 12\s900\sKč měsíčně \+ zálohy na služby 2\s400\sKč/)
  await expect(text).toHaveValue(/okna do dvora/)
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Kopírovat text' }).click()
  await expect(page.getByRole('button', { name: 'Zkopírováno' })).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain('Pronájem bytu 1+kk')
  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Stáhnout fotky (ZIP)' }).click()
  expect((await download).suggestedFilename()).toMatch(/^byt-7c-.*-fotky\.zip$/)
  await page.keyboard.press('Escape')

  // Deleting asks first.
  await page.getByRole('button', { name: 'Smazat fotku 2' }).click()
  await page.getByRole('button', { name: 'Smazat fotku', exact: true }).click()
  await expect(page.getByText('Fotka je smazaná.')).toBeVisible()
  await expect(photos.getByRole('img')).toHaveCount(1)

  // Renaming and deleting from the property table; a property with a lease cannot be deleted.
  await page.goto('/nemovitosti')
  await page.getByRole('button', { name: `Akce pro ${unit}` }).click()
  await page.getByRole('menuitem', { name: 'Upravit' }).click()
  await page.getByLabel('Název').fill(`${unit} upraveno`)
  await page.getByRole('button', { name: 'Uložit' }).click()
  await expect(page.getByText(`Nemovitost ${unit} upraveno je uložená.`)).toBeVisible()
  await page.getByRole('button', { name: `Akce pro ${unit} upraveno` }).click()
  await page.getByRole('menuitem', { name: 'Smazat' }).click()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Smazat nemovitost' }).click()
  await expect(page.getByText(`Nemovitost ${unit} upraveno je smazaná.`)).toBeVisible()
  await expect(page.getByRole('link', { name: `${unit} upraveno` })).toHaveCount(0)

  await page.getByRole('button', { name: 'Akce pro Byt 2B' }).click()
  await page.getByRole('menuitem', { name: 'Smazat' }).click()
  await page.getByRole('button', { name: 'Smazat nemovitost' }).click()
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('Nemovitost se smlouvou nelze smazat')
})

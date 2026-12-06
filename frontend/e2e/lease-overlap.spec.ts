/* #46: one property, one lease at a time; a future lease shows; a tenant with two leases switches. */
import { expect, expectAccessible, signIn, test } from './fixtures'

test('druhá smlouva na stejný byt neprojde, budoucí nájem je vidět a nájemnice přepíná smlouvy', async ({
  page,
  browser,
  freshDemo,
}) => {
  await signIn(page, freshDemo.manager, '/nemovitosti')
  const csrf = (await page.context().cookies()).find((c) => c.name === 'csrftoken')?.value ?? ''
  const leases = `/api/orgs/${freshDemo.pilot}/leases/`
  const body = { property: freshDemo.property_3a, tenant: freshDemo.tenant_jana, start_date: '2030-01-01' }
  const created = await page.request.post(leases, { data: body, headers: { 'X-CSRFToken': csrf } })
  expect(created.status()).toBe(201)
  const lease = await created.json()
  const started = await page.request.post(`${leases}${lease.id}/start/`, {
    data: {},
    headers: { 'X-CSRFToken': csrf },
  })
  expect(started.status()).toBe(200)
  // The double lease from the bug report is refused with a reason.
  const twice = await page.request.post(leases, { data: body, headers: { 'X-CSRFToken': csrf } })
  expect(twice.status()).toBe(400)
  expect(JSON.stringify(await twice.json())).toContain('je v tu dobu pronajaté')

  await page.reload()
  const row = page.getByRole('row', { name: /Byt 3A/ })
  await expect(row).toContainText('Jana Nováková')
  await expect(row).toContainText('od 1. 1. 2030')

  const context = await browser.newContext()
  const tenant = await context.newPage()
  await signIn(tenant, freshDemo.email('jana.novakova@example.test'), `/portal/${freshDemo.lease_2b}`)
  await expect(tenant.getByRole('heading', { name: 'Byt 2B', level: 1 })).toBeVisible()
  await tenant.getByRole('button', { name: 'Přepnout smlouvu (2)' }).click()
  await expect(tenant.getByRole('menuitem', { name: /Byt 2B/ })).toHaveAttribute('aria-current', 'true')
  await tenant.getByRole('menuitem', { name: /Byt 3A/ }).click()
  await expect(tenant.getByRole('heading', { name: 'Byt 3A', level: 1 })).toBeVisible()
  await expect(tenant).toHaveURL(new RegExp(`/portal/${lease.id}$`))
  await expectAccessible(tenant)
  await context.close()
})

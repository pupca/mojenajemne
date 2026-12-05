import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, api } from '../lib/api'
import { formatCzk, formatDate, parseCzk, todayIso } from '../lib/format'
import type { Amendment, AmendmentChange, AmendmentPreview, ChargeRule, Lease, Property } from '../lib/types'
import { useSubmit } from '../lib/useSubmit'
import { FormShell } from './forms'
import { Amount, Button, Field, Notice, Panel, SelectField } from './app-ui'
import { PanelSkeleton } from './skeletons'
import { LeaseEditDialog } from './LeaseEditDialog'

type Props = { orgId: number; lease: Lease; onChanged: (message: string) => Promise<void> | void }

function period(from: string, to: string | null) {
  return to ? `${formatDate(from)} – ${formatDate(to)}` : `od ${formatDate(from)}`
}

/** "Smlouva a dodatky": current terms, scheduled changes, amendments and a new amendment. */
export function LeaseTerms({ orgId, lease, onChanged }: Props) {
  const base = `/api/orgs/${orgId}/leases/${lease.id}/amendments/`
  const [amendments, setAmendments] = useState<Amendment[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [previewId, setPreviewId] = useState<number | null>(null)
  const [editing, setEditing] = useState(false)

  const load = useCallback(async () => {
    try {
      setAmendments(await api<Amendment[]>(base))
      setLoadError('')
    } catch {
      setLoadError('Dodatky se nepodařilo načíst.')
    }
  }, [base])

  useEffect(() => {
    api<Amendment[]>(base)
      .then(setAmendments)
      .catch(() => setLoadError('Dodatky se nepodařilo načíst.'))
  }, [base])

  const today = todayIso()
  // Before the lease starts, "current" means the terms on its first day.
  const asOf = lease.start_date > today ? lease.start_date : today
  const current = lease.charge_rules.filter((r) => r.valid_from <= asOf && (!r.valid_to || r.valid_to >= asOf))
  const scheduled = lease.charge_rules.filter((r) => r.valid_from > asOf)
  const ended = lease.charge_rules.filter((r) => r.valid_to && r.valid_to < asOf)
  const currentTotal = current.reduce((sum, r) => sum + r.amount, 0)

  async function changed(message: string) {
    setPreviewId(null)
    await load()
    await onChanged(message)
  }

  return (
    <Panel aria-labelledby="lease-terms-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="lease-terms-heading" className="font-display text-2xl font-bold">
          Smlouva a dodatky
        </h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setEditing(true)}>
            Upravit smlouvu
          </Button>
          <Button variant="secondary" onClick={() => setFormOpen(!formOpen)} aria-expanded={formOpen}>
            Nový dodatek
          </Button>
        </div>
      </div>
      <LeaseEditDialog
        orgId={orgId}
        lease={lease}
        open={editing}
        onClose={() => setEditing(false)}
        onSaved={onChanged}
      />
      <p className="mt-1 text-muted-foreground">
        Nájem {period(lease.start_date, lease.end_date)} · platí se předem, do {lease.due_day}. dne předchozího měsíce
      </p>
      <ContactPerson orgId={orgId} lease={lease} onChanged={onChanged} />

      {formOpen && (
        <AmendmentForm
          base={base}
          lease={lease}
          orgId={orgId}
          number={(amendments?.length ?? 0) + 1}
          onCancel={() => setFormOpen(false)}
          onCreated={async (id) => {
            setFormOpen(false)
            await load()
            setPreviewId(id)
          }}
        />
      )}

      <h3 className="mt-6 font-semibold">
        {asOf === today ? 'Aktuální měsíční položky' : `Měsíční položky od ${formatDate(asOf)}`}
      </h3>
      {current.length === 0 ? (
        <p className="mt-1 text-muted-foreground">Zatím není nastavená žádná měsíční položka.</p>
      ) : (
        <RuleList rules={current} total={currentTotal} />
      )}

      {scheduled.length > 0 && (
        <>
          <h3 className="mt-6 font-semibold">Naplánované změny</h3>
          <RuleList rules={scheduled} />
        </>
      )}

      {ended.length > 0 && (
        <details className="mt-6">
          <summary className="cursor-pointer font-semibold">Ukončené položky ({ended.length})</summary>
          <RuleList rules={ended} />
        </details>
      )}

      <h3 className="mt-6 font-semibold">Dodatky</h3>
      {loadError && <Notice tone="danger">{loadError}</Notice>}
      {amendments?.length === 0 && <p className="mt-1 text-muted-foreground">Zatím žádné dodatky.</p>}
      <ul className="mt-2 divide-y divide-border">
        {amendments?.map((a) => (
          <li key={a.id} className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <span className="font-medium">{a.label}</span>
                <span className="block text-sm text-muted-foreground">
                  účinnost od {formatDate(a.effective_from)}
                  {a.signed_on && ` · podepsán ${formatDate(a.signed_on)}`}
                </span>
              </span>
              <span className="flex items-center gap-2">
                <span
                  className={`rounded-full px-3 py-1 text-sm font-medium ${
                    a.status === 'confirmed'
                      ? a.effective_from > today
                        ? 'bg-info-bg text-info-fg'
                        : 'bg-success-bg text-success-fg'
                      : 'bg-warning-bg text-warning-fg'
                  }`}
                >
                  {a.status === 'confirmed' ? (a.effective_from > today ? 'Naplánovaný' : 'Potvrzený') : 'Koncept'}
                </span>
                {a.status === 'draft' && (
                  <Button
                    variant="ghost"
                    className="min-h-0 px-2"
                    aria-expanded={previewId === a.id}
                    onClick={() => setPreviewId(previewId === a.id ? null : a.id)}
                  >
                    {previewId === a.id ? 'Skrýt náhled' : 'Náhled a potvrzení'}
                  </Button>
                )}
              </span>
            </div>
            {previewId === a.id && <AmendmentReview base={base} amendment={a} onDone={changed} />}
          </li>
        ))}
      </ul>
    </Panel>
  )
}

const KIND_ORDER = { rent: 0, advance: 1, extra_rent: 2 }

function RuleList({ rules, total }: { rules: ChargeRule[]; total?: number }) {
  const sorted = [...rules].sort(
    (a, b) => a.valid_from.localeCompare(b.valid_from) || KIND_ORDER[a.kind] - KIND_ORDER[b.kind],
  )
  return (
    <ul className="mt-2 space-y-1">
      {sorted.map((r) => (
        <li key={r.id} className="flex flex-wrap justify-between gap-x-4">
          <span>
            {r.label}
            <span className="block text-sm text-muted-foreground">{period(r.valid_from, r.valid_to)}</span>
          </span>
          <Amount value={r.amount} className="font-semibold" />
        </li>
      ))}
      {total !== undefined && (
        <li className="flex justify-between gap-4 border-t border-border pt-2 font-semibold">
          <span>Měsíčně celkem</span>
          <Amount value={total} />
        </li>
      )}
    </ul>
  )
}

type ChangeRow = {
  id: number
  kind: AmendmentChange['kind']
  item_key: string
  label: string
  property: string
  amount: string
  valid_to: string
}

let nextRowId = 1

function firstOfNextMonth() {
  const d = new Date()
  return new Date(d.getFullYear(), d.getMonth() + 1, 1).toLocaleDateString('sv-SE')
}

function AmendmentForm({
  base,
  lease,
  orgId,
  number,
  onCancel,
  onCreated,
}: {
  base: string
  lease: Lease
  orgId: number
  number: number
  onCancel: () => void
  onCreated: (id: number) => Promise<void>
}) {
  // Latest version of each item, so a rate change offers every item once. Rent first.
  const latest = new Map(
    [...lease.charge_rules]
      .sort((a, b) => a.valid_from.localeCompare(b.valid_from))
      .map((r) => [r.item_key, r]),
  )
  const items = [...latest.values()].sort(
    (a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || a.label.localeCompare(b.label, 'cs'),
  )
  const [properties, setProperties] = useState<Property[]>([])
  const newRow = (kind: ChangeRow['kind'] = 'set_amount'): ChangeRow => ({
    id: nextRowId++,
    kind,
    item_key: items[0]?.item_key ?? '',
    label: '',
    property: '',
    amount: '',
    valid_to: '',
  })
  const [rows, setRows] = useState<ChangeRow[]>(() => [newRow(items.length ? 'set_amount' : 'add_item')])
  const { busy, error, errors, setErrors, run } = useSubmit(() => {})

  useEffect(() => {
    api<Property[]>(`/api/orgs/${orgId}/properties/`)
      .then((list) => setProperties(list.filter((x) => x.id !== lease.property)))
      .catch(() => setProperties([]))
  }, [orgId, lease.property])

  const update = (id: number, patch: Partial<ChangeRow>) =>
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)))

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const local: Record<string, string> = {}
    const changes: AmendmentChange[] = []
    rows.forEach((r, i) => {
      const amount = parseCzk(r.amount)
      if (amount === null || amount <= 0) local[`changes.${i}.amount`] = 'Zadejte kladnou částku.'
      if (r.kind === 'add_item' && !r.label.trim()) local[`changes.${i}.label`] = 'Zadejte popis nové položky.'
      if (amount === null || amount <= 0) return
      changes.push(
        r.kind === 'set_amount'
          ? { kind: 'set_amount', item_key: r.item_key, amount }
          : {
              kind: 'add_item',
              label: r.label.trim(),
              charge_kind: 'extra_rent',
              property: r.property ? Number(r.property) : null,
              amount,
              valid_to: r.valid_to || null,
            },
      )
    })
    if (!rows.length) local.changes = 'Přidejte alespoň jednu změnu.'
    if (Object.keys(local).length) {
      setErrors(local)
      return
    }
    run(async () => {
      const created = await api<Amendment>(base, {
        method: 'POST',
        json: {
          label: String(form.get('label')).trim(),
          signed_on: form.get('signed_on') || null,
          effective_from: form.get('effective_from'),
          changes,
        },
      })
      await onCreated(created.id)
      return ''
    })
  }

  return (
    <FormShell title="Nový dodatek" submitLabel="Pokračovat na náhled" onSubmit={submit} onCancel={onCancel} busy={busy} error={error}>
      <Field label="Označení" name="label" defaultValue={`Dodatek č. ${number}`} required error={errors.label} />
      <Field label="Datum podpisu" name="signed_on" type="date" defaultValue={todayIso()} error={errors.signed_on} />
      <Field label="Účinnost od" name="effective_from" type="date" defaultValue={firstOfNextMonth()} required error={errors.effective_from} />
      <div className="hidden sm:block" />

      <fieldset className="space-y-4 sm:col-span-2">
        <legend className="font-semibold">Změny</legend>
        {errors.changes && <p className="text-sm text-danger-fg">{errors.changes}</p>}
        {rows.map((r, i) => (
          <div key={r.id} className="grid gap-3 rounded-[8px] border border-border p-3 sm:grid-cols-2">
            <SelectField
              label="Typ změny"
              id={`change-${r.id}-kind`}
              value={r.kind}
              onChange={(e) => update(r.id, { kind: e.target.value as ChangeRow['kind'] })}
            >
              <option value="set_amount" disabled={!items.length}>
                Změna sazby
              </option>
              <option value="add_item">Nová položka (např. stání)</option>
            </SelectField>
            {r.kind === 'set_amount' ? (
              <SelectField
                label="Položka"
                id={`change-${r.id}-item`}
                value={r.item_key}
                onChange={(e) => update(r.id, { item_key: e.target.value })}
                error={errors[`changes.${i}.item_key`]}
              >
                {items.map((item) => (
                  <option key={item.item_key} value={item.item_key}>
                    {item.label} (nyní {formatCzk(item.amount)})
                  </option>
                ))}
              </SelectField>
            ) : (
              <Field
                label="Popis položky"
                id={`change-${r.id}-label`}
                placeholder="např. Stání G12"
                value={r.label}
                onChange={(e) => update(r.id, { label: e.target.value })}
                error={errors[`changes.${i}.label`]}
              />
            )}
            <Field
              label={r.kind === 'set_amount' ? 'Nová částka (Kč)' : 'Částka měsíčně (Kč)'}
              id={`change-${r.id}-amount`}
              inputMode="decimal"
              value={r.amount}
              onChange={(e) => update(r.id, { amount: e.target.value })}
              error={errors[`changes.${i}.amount`]}
            />
            {r.kind === 'add_item' && (
              <>
                <SelectField
                  label="Další nemovitost (nepovinné)"
                  id={`change-${r.id}-property`}
                  value={r.property}
                  onChange={(e) => {
                    const prop = properties.find((u) => String(u.id) === e.target.value)
                    update(r.id, { property: e.target.value, label: r.label || prop?.name || '' })
                  }}
                  error={errors[`changes.${i}.property`]}
                >
                  <option value="">Bez nemovitosti</option>
                  {properties.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name}
                      {u.address ? ` · ${u.address}` : ''}
                    </option>
                  ))}
                </SelectField>
                <Field
                  label="Platnost do (nepovinné)"
                  id={`change-${r.id}-valid-to`}
                  type="date"
                  value={r.valid_to}
                  onChange={(e) => update(r.id, { valid_to: e.target.value })}
                  error={errors[`changes.${i}.valid_to`]}
                />
              </>
            )}
            <div className="flex items-end sm:col-span-2 sm:justify-end">
              <Button type="button" variant="ghost" className="min-h-0 px-2" onClick={() => setRows((rs) => rs.filter((x) => x.id !== r.id))}>
                Odebrat změnu
              </Button>
            </div>
          </div>
        ))}
        <Button type="button" variant="secondary" onClick={() => setRows((rs) => [...rs, newRow(items.length ? 'set_amount' : 'add_item')])}>
          Přidat změnu
        </Button>
      </fieldset>
    </FormShell>
  )
}

function AmendmentReview({
  base,
  amendment,
  onDone,
}: {
  base: string
  amendment: Amendment
  onDone: (message: string) => Promise<void>
}) {
  const [preview, setPreview] = useState<AmendmentPreview | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api<AmendmentPreview>(`${base}${amendment.id}/preview/`)
      .then(setPreview)
      .catch(() => setError('Náhled dodatku se nepodařilo načíst.'))
  }, [base, amendment.id])

  async function act(action: 'confirm' | 'delete') {
    setBusy(true)
    setError('')
    try {
      if (action === 'confirm') {
        await api(`${base}${amendment.id}/confirm/`, { method: 'POST' })
        await onDone(`${amendment.label} je potvrzený, změny platí od ${formatDate(amendment.effective_from)}.`)
      } else {
        await api(`${base}${amendment.id}/`, { method: 'DELETE' })
        await onDone(`Koncept ${amendment.label} je smazaný.`)
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Akce se nepodařila.')
    } finally {
      setBusy(false)
    }
  }

  if (!preview) return error ? <Notice tone="danger">{error}</Notice> : <PanelSkeleton rows={2} />

  const diff = preview.monthly_total_after - preview.monthly_total_before
  const blocked = preview.affected_issued_charges.length > 0
  return (
    <div className="mt-3 space-y-4 rounded-[12px] border border-border bg-background p-4" aria-label={`Náhled: ${amendment.label}`} role="region">
      <h4 className="font-display text-lg font-bold">Dopad dodatku od {formatDate(preview.effective_from)}</h4>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="text-sm text-muted-foreground">
              <th className="py-2 pr-3 font-medium">Položka</th>
              <th className="py-2 pr-3 text-right font-medium">Dosud</th>
              <th className="py-2 pr-3 text-right font-medium">Nově</th>
              <th className="hidden py-2 font-medium sm:table-cell">Platnost</th>
            </tr>
          </thead>
          <tbody>
            {preview.changes.map((c) => (
              <tr key={c.item_key} className="border-t border-border">
                <td className="py-2 pr-3">
                  {c.label}
                  <span className="block text-sm text-muted-foreground sm:hidden">{period(c.valid_from, c.valid_to)}</span>
                </td>
                <td className="py-2 pr-3 text-right">{c.old_amount === null ? 'nová položka' : <Amount value={c.old_amount} />}</td>
                <td className="py-2 pr-3 text-right font-semibold">
                  <Amount value={c.new_amount} />
                </td>
                <td className="hidden py-2 sm:table-cell">{period(c.valid_from, c.valid_to)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="grid max-w-md grid-cols-[1fr_auto] gap-y-1">
        <dt>Měsíčně dosud</dt>
        <dd className="text-right">
          <Amount value={preview.monthly_total_before} />
        </dd>
        <dt className="font-semibold">Měsíčně nově</dt>
        <dd className="text-right font-semibold">
          <Amount value={preview.monthly_total_after} />
          <span className="block text-sm font-normal text-muted-foreground">
            {diff === 0 ? 'beze změny' : `${diff > 0 ? '+' : '−'} ${formatCzk(Math.abs(diff))}`}
          </span>
        </dd>
      </dl>
      {preview.warnings.map((w) => (
        <p key={w} className="rounded-[8px] bg-warning-bg px-4 py-3 text-warning-fg">
          {w}
        </p>
      ))}
      {blocked && (
        <div className="rounded-[8px] bg-warning-bg px-4 py-3 text-warning-fg">
          <p className="font-semibold">Dodatek se týká už vystavených předpisů:</p>
          <ul className="mt-1 list-disc pl-5">
            {preview.affected_issued_charges.map((c) => (
              <li key={c.id}>
                {c.label} · {formatDate(c.period)} · {formatCzk(c.amount)}
              </li>
            ))}
          </ul>
          <p className="mt-1">Korekce zatím nejsou podporované. Zvolte pozdější účinnost, nebo koncept smažte.</p>
        </div>
      )}
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => act('confirm')} disabled={busy || blocked}>
          Potvrdit dodatek
        </Button>
        <Button variant="secondary" onClick={() => act('delete')} disabled={busy}>
          Smazat koncept
        </Button>
      </div>
    </div>
  )
}

/** The one tenant the app talks to (e-mails, signatures, portal). Changeable with co-tenants. */
function ContactPerson({ orgId, lease, onChanged }: Props) {
  const [error, setError] = useState('')
  const [inviting, setInviting] = useState(false)
  const contact = lease.contact_detail
  if (!contact) return null

  async function invite() {
    if (!contact) return
    setError('')
    setInviting(true)
    try {
      await api(`/api/orgs/${orgId}/tenants/${contact.id}/portal-invite/`, { method: 'POST' })
      await onChanged(`Pozvánka do portálu je odeslaná na ${contact.email}.`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Pozvánku se nepodařilo odeslat.')
    } finally {
      setInviting(false)
    }
  }

  async function change(id: number) {
    setError('')
    try {
      await api(`/api/orgs/${orgId}/leases/${lease.id}/`, { method: 'PATCH', json: { contact: id } })
      const name = lease.tenant_list.find((t) => t.id === id)?.name
      await onChanged(`Kontaktní osoba je ${name}.`)
    } catch {
      setError('Kontaktní osobu se nepodařilo změnit.')
    }
  }

  return (
    <div className="mt-4 space-y-2">
      {lease.tenant_list.length > 1 ? (
        <div className="max-w-sm">
          <SelectField
            label="Kontaktní osoba"
            name="contact"
            id="lease-contact"
            value={contact.id}
            onChange={(e) => void change(Number(e.target.value))}
          >
            {lease.tenant_list.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </SelectField>
        </div>
      ) : (
        <p>
          <span className="text-muted-foreground">Kontaktní osoba:</span> <span className="font-medium">{contact.name}</span>
        </p>
      )}
      <p className="text-sm text-muted-foreground">
        {contact.email
          ? `E-maily a žádosti o podpis chodí na ${contact.email}.`
          : 'Kontaktní osoba nemá e-mail. Doplňte ho u nájemníka, jinak ji nepůjde pozvat do portálu ani vyžádat podpis.'}
      </p>
      {contact.email && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
          <span>
            <span className="text-muted-foreground">Portál nájemníka: </span>
            {contact.portal_status === 'active'
              ? 'používá'
              : contact.portal_status === 'invited'
                ? `pozvánka odeslána ${contact.portal_invited_at ? formatDate(contact.portal_invited_at.slice(0, 10)) : ''}`
                : 'zatím bez přístupu'}
          </span>
          {contact.portal_status !== 'active' && (
            <Button variant="secondary" size="sm" className="min-h-8" disabled={inviting} onClick={() => void invite()}>
              {contact.portal_status === 'invited' ? 'Poslat pozvánku znovu' : 'Pozvat do portálu'}
            </Button>
          )}
        </div>
      )}
      {error && <Notice tone="danger">{error}</Notice>}
    </div>
  )
}

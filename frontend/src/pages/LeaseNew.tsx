import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { Plus, Trash2 } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { useBreadcrumbs } from '../components/Layout'
import { useSubmit } from '../lib/useSubmit'
import { Amount, Button, Field, Notice, PageHeader, Panel, SelectField } from '../components/app-ui'
import { api } from '../lib/api'
import { parseCzk } from '../lib/format'
import type { ChargeRuleKind, Lease, Property, Unit, UnitKind } from '../lib/types'
import { useSession } from '../session'

const UNIT_KINDS: [UnitKind, string][] = [
  ['flat', 'Byt'],
  ['garage', 'Garáž'],
  ['parking', 'Parkovací stání'],
  ['commercial', 'Nebytový prostor'],
  ['other', 'Jiné'],
]

const RULE_KINDS: [ChargeRuleKind, string][] = [
  ['rent', 'Nájemné'],
  ['advance', 'Záloha na služby'],
  ['unit_rent', 'Nájemné za vedlejší jednotku'],
]

type RuleRow = { id: number; item_key?: string; kind: ChargeRuleKind; label: string; amount: string }

let nextRowId = 1
const row = (r: Omit<RuleRow, 'id'>): RuleRow => ({ id: nextRowId++, ...r })

/** First day of next month, the usual start of a new lease. */
function nextMonthIso() {
  const d = new Date()
  return new Date(d.getFullYear(), d.getMonth() + 1, 1).toLocaleDateString('sv-SE')
}

export function LeaseNew() {
  const { organization } = useSession()
  const navigate = useNavigate()
  const orgBase = `/api/orgs/${organization?.id}/`
  const [units, setUnits] = useState<Unit[] | null>(null)
  const [properties, setProperties] = useState<Property[]>([])
  const [loadError, setLoadError] = useState('')
  const [unitMode, setUnitMode] = useState<'existing' | 'new'>('existing')
  const [propertyChoice, setPropertyChoice] = useState<string>('new')
  const [rules, setRules] = useState<RuleRow[]>(() => [
    row({ item_key: 'rent', kind: 'rent', label: 'Nájemné', amount: '' }),
    row({ item_key: 'advance-services', kind: 'advance', label: 'Zálohy na služby', amount: '' }),
  ])
  const { busy, error, errors, setErrors, run } = useSubmit(() => {})
  useBreadcrumbs([{ label: 'Smlouvy', to: '/smlouvy' }, { label: 'Nová smlouva' }])

  useEffect(() => {
    if (!organization) return
    Promise.all([api<Unit[]>(`${orgBase}units/`), api<Property[]>(`${orgBase}properties/`)])
      .then(([u, p]) => {
        setUnits(u)
        setProperties(p)
        if (!u.length) setUnitMode('new')
        if (p.length) setPropertyChoice(String(p[0].id))
      })
      .catch(() => setLoadError('Jednotky se nepodařilo načíst.'))
  }, [organization, orgBase])

  const parsed = rules.map((r) => (r.amount.trim() ? parseCzk(r.amount) : 0))
  const monthlyTotal = parsed.reduce<number>((sum, a) => sum + (a ?? 0), 0)

  function updateRule(id: number, patch: Partial<RuleRow>) {
    setRules((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)))
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const local: Record<string, string> = {}
    const initialRules: { item_key?: string; kind: ChargeRuleKind; label: string; amount: number }[] = []
    rules.forEach((r, i) => {
      if (!r.amount.trim()) return
      const amount = parseCzk(r.amount)
      if (amount === null || amount <= 0) local[`initial_rules.${i}.amount`] = 'Zadejte kladnou částku.'
      else if (!r.label.trim()) local[`initial_rules.${i}.label`] = 'Zadejte popis položky.'
      else initialRules.push({ item_key: r.item_key, kind: r.kind, label: r.label.trim(), amount })
    })
    if (Object.keys(local).length) {
      setErrors(local)
      return
    }
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const payload: Record<string, unknown> = {
      tenant_names: text('tenant_names'),
      start_date: text('start_date'),
      end_date: text('end_date') || null,
      due_day: Number(text('due_day')),
      status: form.get('active') ? 'active' : 'draft',
      variable_symbol: text('variable_symbol'),
      bank_account: text('bank_account'),
      initial_rules: initialRules,
    }
    if (unitMode === 'existing') payload.unit = Number(form.get('unit')) || undefined
    else
      payload.new_unit = {
        ...(propertyChoice === 'new'
          ? { property_name: text('property_name'), property_address: text('property_address') }
          : { property: Number(propertyChoice) }),
        label: text('unit_label'),
        kind: form.get('unit_kind'),
      }
    run(async () => {
      const lease = await api<Lease>(`${orgBase}leases/`, { method: 'POST', json: payload })
      navigate(`/smlouvy/${lease.id}`, {
        state: { message: `Smlouva pro ${lease.unit_label} je založená.` },
      })
      return ''
    })
  }

  if (loadError) return <Notice tone="danger">{loadError}</Notice>
  if (!units) return <p className="text-muted-foreground">Načítám…</p>

  const byProperty = new Map<string, Unit[]>()
  for (const u of units) byProperty.set(u.property_name, [...(byProperty.get(u.property_name) ?? []), u])
  const firstFree = units.find((u) => u.status === 'available') ?? units[0]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nová nájemní smlouva"
        description="Jednotka, nájemníci, platební údaje a měsíční předpis. Vše jde později upravit dodatkem."
      />

      <form onSubmit={submit} noValidate className="space-y-6">
        {error && <Notice tone="danger">{error}</Notice>}

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">Jednotka</h2>
          <RadioGroup
            aria-label="Jednotka"
            value={unitMode}
            onValueChange={(v) => setUnitMode(v as 'existing' | 'new')}
            className="flex flex-wrap gap-x-6 gap-y-2"
          >
            <div className="flex min-h-11 items-center gap-2">
              <RadioGroupItem value="existing" id="unit-mode-existing" disabled={!units.length} />
              <Label htmlFor="unit-mode-existing" className="text-base font-normal">
                Evidovaná jednotka
              </Label>
            </div>
            <div className="flex min-h-11 items-center gap-2">
              <RadioGroupItem value="new" id="unit-mode-new" />
              <Label htmlFor="unit-mode-new" className="text-base font-normal">
                Nová jednotka
              </Label>
            </div>
          </RadioGroup>

          {unitMode === 'existing' ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField label="Jednotka" name="unit" defaultValue={firstFree?.id} error={errors.unit}>
                {[...byProperty].map(([name, list]) => (
                  <optgroup key={name} label={name}>
                    {list.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.label}
                        {u.status === 'rented' ? ' (pronajatá)' : ''}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </SelectField>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField
                label="Nemovitost"
                name="property_choice"
                value={propertyChoice}
                onChange={(e) => setPropertyChoice(e.target.value)}
                error={errors['new_unit.property']}
              >
                {properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
                <option value="new">Nová nemovitost…</option>
              </SelectField>
              {propertyChoice === 'new' ? (
                <>
                  <Field label="Název nemovitosti" id="property_name" name="property_name" required error={errors['new_unit.property_name']} />
                  <Field label="Adresa" id="property_address" name="property_address" autoComplete="street-address" error={errors['new_unit.property_address']} />
                </>
              ) : (
                <div className="hidden sm:block" />
              )}
              <Field label="Označení jednotky" id="unit_label" name="unit_label" placeholder="např. Byt 2B" required error={errors['new_unit.label'] ?? errors.unit} />
              <SelectField label="Typ jednotky" name="unit_kind" defaultValue="flat" error={errors['new_unit.kind']}>
                {UNIT_KINDS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </SelectField>
            </div>
          )}
        </Panel>

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">Nájemníci a doba nájmu</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <Field label="Nájemníci" name="tenant_names" placeholder="Jméno a příjmení, více osob oddělte čárkou" required error={errors.tenant_names} />
            </div>
            <Field label="Začátek nájmu" name="start_date" type="date" defaultValue={nextMonthIso()} required error={errors.start_date} />
            <Field label="Konec nájmu (nepovinné)" name="end_date" type="date" error={errors.end_date} />
            <Field label="Den splatnosti v měsíci" name="due_day" type="number" min={1} max={31} defaultValue={15} required error={errors.due_day} />
          </div>
          <div className="flex min-h-11 items-center gap-2">
            <Checkbox id="active" name="active" defaultChecked />
            <Label htmlFor="active" className="text-base font-normal">
              Smlouva je platná, vystavovat předpisy
            </Label>
          </div>
        </Panel>

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">Platební údaje</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cílový účet" name="bank_account" placeholder="např. 19-2000145399/0800" error={errors.bank_account} />
            <Field label="Variabilní symbol" name="variable_symbol" inputMode="numeric" maxLength={10} error={errors.variable_symbol} />
          </div>
        </Panel>

        <Panel className="space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold">Měsíční předpis</h2>
            <p className="text-sm text-muted-foreground">
              Položky platí od začátku nájmu. Pozdější změny sazeb zadáte dodatkem. Prázdné položky se neuloží.
            </p>
          </div>
          <ul className="space-y-4">
            {rules.map((r, i) => (
              <li key={r.id} className="grid items-start gap-3 border-t border-border pt-4 first:border-t-0 first:pt-0 sm:grid-cols-[1fr_12rem_10rem_auto]">
                <Field label="Popis" id={`rule-${r.id}-label`} value={r.label} onChange={(e) => updateRule(r.id, { label: e.target.value })} error={errors[`initial_rules.${i}.label`]} />
                <SelectField label="Typ" id={`rule-${r.id}-kind`} value={r.kind} onChange={(e) => updateRule(r.id, { kind: e.target.value as ChargeRuleKind })}>
                  {RULE_KINDS.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </SelectField>
                <Field label="Částka (Kč)" id={`rule-${r.id}-amount`} inputMode="decimal" value={r.amount} onChange={(e) => updateRule(r.id, { amount: e.target.value })} error={errors[`initial_rules.${i}.amount`]} />
                <Button
                  type="button"
                  variant="ghost"
                  className="text-muted-foreground sm:mt-5.5"
                  aria-label={`Odebrat položku ${r.label || i + 1}`}
                  onClick={() => setRules((rs) => rs.filter((x) => x.id !== r.id))}
                >
                  <Trash2 aria-hidden="true" />
                  <span className="sm:sr-only">Odebrat</span>
                </Button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-4">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setRules((rs) => [...rs, row({ kind: 'advance', label: '', amount: '' })])}
            >
              <Plus aria-hidden="true" />
              Přidat položku
            </Button>
            <p className="flex items-baseline gap-3 text-muted-foreground">
              Měsíčně celkem <Amount value={monthlyTotal} className="font-display text-2xl font-extrabold text-foreground" />
            </p>
          </div>
        </Panel>

        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            {busy ? 'Ukládám…' : 'Založit smlouvu'}
          </Button>
          <Button type="button" variant="secondary" onClick={() => navigate('/smlouvy')}>
            Zrušit
          </Button>
        </div>
      </form>
    </div>
  )
}

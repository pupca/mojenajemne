import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { ChevronRight, Plus, Trash2 } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { useBreadcrumbs } from '../components/Layout'
import { PageSkeleton } from '../components/skeletons'
import { useSubmit } from '../lib/useSubmit'
import { Amount, Button, Field, Notice, PageHeader, Panel, SelectField } from '../components/app-ui'
import { api } from '../lib/api'
import { parseCzk } from '../lib/format'
import type { ChargeRuleKind, Lease, Property, Tenant } from '../lib/types'
import { PROPERTY_KINDS } from '../components/domain'
import { useSession } from '../session'
import { TenantContractFields } from '../components/TenantContractFields'
import { VariableSymbolField } from '../components/VariableSymbolField'
import { type ContractDetails, detailsPayload, emptyDetails, withBirthDate } from '../lib/tenantDetails'

const RULE_KINDS: [ChargeRuleKind, string][] = [
  ['rent', 'Nájemné'],
  ['advance', 'Záloha na služby'],
  ['extra_rent', 'Nájemné za další nemovitost'],
]

type RuleRow = { id: number; item_key?: string; kind: ChargeRuleKind; label: string; amount: string }

let nextRowId = 1
const row = (r: Omit<RuleRow, 'id'>): RuleRow => ({ id: nextRowId++, ...r })

/** First day of next month, the usual start of a new lease. */
function nextMonthIso() {
  const d = new Date()
  return new Date(d.getFullYear(), d.getMonth() + 1, 1).toLocaleDateString('sv-SE')
}

type Person = { id: number; name: string; email: string; phone: string; details: ContractDetails }
let nextPersonId = 1
const person = (): Person => ({ id: nextPersonId++, name: '', email: '', phone: '', details: emptyDetails() })

/** New tenant: the person (or an existing one), then the property and the lease terms. */
export function TenantNew() {
  const [params] = useSearchParams()
  const presetProperty = params.get('nemovitost')
  const presetTenant = params.get('najemnik')
  const { organization } = useSession()
  const navigate = useNavigate()
  const orgBase = `/api/orgs/${organization?.id}/`
  const [tenants, setTenants] = useState<Tenant[]>([])
  const [tenantMode, setTenantMode] = useState<'new' | 'existing'>(presetTenant ? 'existing' : 'new')
  const [people, setPeople] = useState<Person[]>(() => [person()])
  const [openDetails, setOpenDetails] = useState<Set<number>>(() => new Set())
  const [properties, setProperties] = useState<Property[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [propertyMode, setPropertyMode] = useState<'existing' | 'new'>('existing')
  const [rules, setRules] = useState<RuleRow[]>(() => [
    row({ item_key: 'rent', kind: 'rent', label: 'Nájemné', amount: '' }),
    row({ item_key: 'advance-services', kind: 'advance', label: 'Zálohy na služby', amount: '' }),
  ])
  const { busy, error, errors, setErrors, run } = useSubmit(() => {})
  useBreadcrumbs([{ label: 'Nájemníci', to: '/najemnici' }, { label: 'Nový nájemník' }])

  useEffect(() => {
    if (!organization) return
    Promise.all([api<Property[]>(`${orgBase}properties/`), api<Tenant[]>(`${orgBase}tenants/`)])
      .then(([p, t]) => {
        setProperties(p)
        setTenants(t)
        if (!p.length) setPropertyMode('new')
      })
      .catch(() => setLoadError('Nemovitosti se nepodařilo načíst.'))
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
    if (tenantMode === 'new' && !people[0].name.trim()) local['new_tenants.0.name'] = 'Zadejte jméno a příjmení.'
    if (Object.keys(local).length) {
      setErrors(local)
      return
    }
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const payload: Record<string, unknown> = {
      start_date: text('start_date'),
      end_date: text('end_date') || null,
      due_day: Number(text('due_day')),
      status: form.get('active') ? 'active' : 'draft',
      variable_symbol: text('variable_symbol'),
      bank_account: text('bank_account'),
      initial_rules: initialRules,
    }
    if (tenantMode === 'existing') payload.tenants = [String(form.get('tenant'))]
    else
      payload.new_tenants = people
        .filter((p, i) => i === 0 || p.name.trim())
        .map((p) => ({ name: p.name.trim(), email: p.email.trim(), phone: p.phone.trim(), ...detailsPayload(p.details) }))
    if (propertyMode === 'existing') payload.property = (form.get('property') as string) || undefined
    else
      payload.new_property = {
        name: text('property_name'),
        address: text('property_address'),
        kind: form.get('property_kind'),
      }
    run(async () => {
      const lease = await api<Lease>(`${orgBase}leases/`, { method: 'POST', json: payload })
      navigate(`/smlouvy/${lease.id}`, {
        state: { message: `Nájemník ${lease.tenant_names} má smlouvu na ${lease.property_name}. Smlouva je založená.` },
      })
      return ''
    })
  }

  if (loadError) return <Notice tone="danger">{loadError}</Notice>
  if (!properties) return <PageSkeleton panels={1} />

  const firstFree =
    properties.find((p) => String(p.id) === presetProperty) ??
    properties.find((p) => p.occupancy === 'vacant') ??
    properties[0]

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nový nájemník"
        description="Kdo, kde a za kolik. Smlouva vznikne přidělením nemovitosti; podmínky lze později změnit dodatkem."
      />

      <form onSubmit={submit} noValidate className="space-y-6">
        {error && <Notice tone="danger">{error}</Notice>}

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">1. Nájemník</h2>
          {tenants.length > 0 && (
            <RadioGroup
              aria-label="Nájemník"
              value={tenantMode}
              onValueChange={(v) => setTenantMode(v as 'new' | 'existing')}
              className="flex flex-wrap gap-x-6 gap-y-2"
            >
              <div className="flex min-h-11 items-center gap-2">
                <RadioGroupItem value="new" id="tenant-mode-new" />
                <Label htmlFor="tenant-mode-new" className="text-base font-normal">
                  Nový nájemník
                </Label>
              </div>
              <div className="flex min-h-11 items-center gap-2">
                <RadioGroupItem value="existing" id="tenant-mode-existing" />
                <Label htmlFor="tenant-mode-existing" className="text-base font-normal">
                  Evidovaný nájemník
                </Label>
              </div>
            </RadioGroup>
          )}
          {tenantMode === 'existing' ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField label="Nájemník" name="tenant" id="tenant" defaultValue={presetTenant ?? tenants[0]?.id} error={errors.tenants}>
                {tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </SelectField>
            </div>
          ) : (
            <ul className="space-y-4">
              {people.map((p, i) => (
                <li key={p.id} className="grid items-start gap-3 border-t border-border pt-4 first:border-t-0 first:pt-0 sm:grid-cols-[1fr_1fr_12rem_auto]">
                  <Field
                    label={i === 0 ? 'Jméno a příjmení' : 'Spolunájemník'}
                    id={`person-${p.id}-name`}
                    autoComplete="off"
                    value={p.name}
                    onChange={(e) => setPeople((ps) => ps.map((x) => (x.id === p.id ? { ...x, name: e.target.value } : x)))}
                    error={errors[`new_tenants.${i}.name`] ?? (i === 0 ? errors.tenants : undefined)}
                  />
                  <Field
                    label={i === 0 ? 'E-mail' : 'E-mail (nepovinné)'}
                    id={`person-${p.id}-email`}
                    type="email"
                    required={i === 0}
                    autoComplete="off"
                    value={p.email}
                    onChange={(e) => setPeople((ps) => ps.map((x) => (x.id === p.id ? { ...x, email: e.target.value } : x)))}
                    error={errors[`new_tenants.${i}.email`]}
                  />
                  <Field
                    label={i === 0 ? 'Telefon' : 'Telefon (nepovinné)'}
                    id={`person-${p.id}-phone`}
                    type="tel"
                    required={i === 0}
                    autoComplete="off"
                    value={p.phone}
                    onChange={(e) => setPeople((ps) => ps.map((x) => (x.id === p.id ? { ...x, phone: e.target.value } : x)))}
                    error={errors[`new_tenants.${i}.phone`]}
                  />
                  {i > 0 ? (
                    <Button
                      type="button"
                      variant="ghost"
                      className="text-muted-foreground sm:mt-5.5"
                      aria-label={`Odebrat spolunájemníka ${p.name || i + 1}`}
                      onClick={() => setPeople((ps) => ps.filter((x) => x.id !== p.id))}
                    >
                      <Trash2 aria-hidden="true" />
                      <span className="sm:sr-only">Odebrat</span>
                    </Button>
                  ) : (
                    <span className="hidden w-10 sm:block" />
                  )}
                  <Collapsible
                    className="sm:col-span-4"
                    // Opens by itself when the server finds a mistake inside.
                    open={openDetails.has(p.id) || Object.keys(errors).some((k) => k.startsWith(`new_tenants.${i}.`) && !/\.(name|email|phone)$/.test(k))}
                    onOpenChange={(open) =>
                      setOpenDetails((s) => {
                        const next = new Set(s)
                        if (open) next.add(p.id)
                        else next.delete(p.id)
                        return next
                      })
                    }
                  >
                    <CollapsibleTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" className="group -ml-2 text-muted-foreground">
                        <ChevronRight aria-hidden="true" className="transition-transform group-data-[state=open]:rotate-90" />
                        Údaje do smlouvy (nepovinné)
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="pt-3">
                      <TenantContractFields
                        idPrefix={`person-${p.id}`}
                        value={p.details}
                        onChange={(patch) =>
                          setPeople((ps) => ps.map((x) => (x.id === p.id ? { ...x, details: withBirthDate(x.details, patch) } : x)))
                        }
                        error={(field) => errors[`new_tenants.${i}.${field}`]}
                      />
                    </CollapsibleContent>
                  </Collapsible>
                </li>
              ))}
              <li>
                <Button type="button" variant="secondary" onClick={() => setPeople((ps) => [...ps, person()])}>
                  <Plus aria-hidden="true" />
                  Přidat spolunájemníka
                </Button>
              </li>
            </ul>
          )}
        </Panel>

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">2. Nemovitost</h2>
          <RadioGroup
            aria-label="Nemovitost"
            value={propertyMode}
            onValueChange={(v) => setPropertyMode(v as 'existing' | 'new')}
            className="flex flex-wrap gap-x-6 gap-y-2"
          >
            <div className="flex min-h-11 items-center gap-2">
              <RadioGroupItem value="existing" id="property-mode-existing" disabled={!properties.length} />
              <Label htmlFor="property-mode-existing" className="text-base font-normal">
                Evidovaná nemovitost
              </Label>
            </div>
            <div className="flex min-h-11 items-center gap-2">
              <RadioGroupItem value="new" id="property-mode-new" />
              <Label htmlFor="property-mode-new" className="text-base font-normal">
                Nová nemovitost
              </Label>
            </div>
          </RadioGroup>

          {propertyMode === 'existing' ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField label="Nemovitost" name="property" defaultValue={firstFree?.id} error={errors.property}>
                {properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.address ? ` · ${p.address}` : ''}
                    {p.occupancy === 'occupied' ? ' (pronajaté)' : ''}
                  </option>
                ))}
              </SelectField>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                label="Název nemovitosti"
                id="property_name"
                name="property_name"
                placeholder="např. Byt 2B"
                required
                error={errors['new_property.name'] ?? errors.property}
              />
              <Field
                label="Adresa"
                id="property_address"
                name="property_address"
                autoComplete="street-address"
                error={errors['new_property.address']}
              />
              <SelectField label="Typ" name="property_kind" defaultValue="flat" error={errors['new_property.kind']}>
                {PROPERTY_KINDS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </SelectField>
            </div>
          )}
        </Panel>

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">3. Doba nájmu</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Začátek nájmu" name="start_date" type="date" defaultValue={nextMonthIso()} required error={errors.start_date} />
            <Field label="Konec nájmu (nepovinné)" name="end_date" type="date" error={errors.end_date} />
            <Field label="Den splatnosti v měsíci" name="due_day" type="number" min={1} max={31} defaultValue={15} required error={errors.due_day} />
          </div>
          <p className="text-sm text-muted-foreground">
            Nájemné se platí předem: nájem za leden je splatný v den splatnosti v prosinci, první měsíc při začátku
            nájmu.
          </p>
          <div className="grid gap-1">
            <div className="flex min-h-11 items-center gap-2">
              <Checkbox id="active" name="active" aria-describedby="active-help" />
              <Label htmlFor="active" className="text-base font-normal">
                Spustit nájem hned a vystavit předpisy
              </Label>
            </div>
            <p id="active-help" className="text-sm text-muted-foreground">
              Bez zaškrtnutí vznikne koncept: smlouvu můžete upravit, poslat k náhledu a podepsat a nájem spustit
              později v detailu smlouvy. Hned spusťte jen nájem, který už běží.
            </p>
          </div>
        </Panel>

        <Panel className="space-y-4">
          <h2 className="font-display text-lg font-bold">4. Platební údaje</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cílový účet" name="bank_account" placeholder="např. 19-2000145399/0800" error={errors.bank_account} />
            <VariableSymbolField orgId={organization?.id ?? ''} id="variable_symbol" error={errors.variable_symbol} />
          </div>
        </Panel>

        <Panel className="space-y-4">
          <div>
            <h2 className="font-display text-lg font-bold">5. Měsíční předpis</h2>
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
            {busy ? 'Ukládám…' : 'Uložit nájemníka a smlouvu'}
          </Button>
          <Button type="button" variant="secondary" onClick={() => navigate(-1)}>
            Zrušit
          </Button>
        </div>
      </form>
    </div>
  )
}

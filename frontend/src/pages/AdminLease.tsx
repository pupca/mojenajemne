/*
 * Administrace → smlouvy organizace (#121). Its own admin API, more liberal than the app: the
 * start, property and status change even with charges, items are edited without an amendment and
 * a lease is deleted with all its history. Every change goes to the audit.
 */
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ChevronLeft, Pencil, Play, Plus, Trash2 } from 'lucide-react'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, Button, Field, Notice, PageHeader, Panel, SelectField } from '../components/app-ui'
import { DebtBadge, LeaseStatusBadge, leasePeriod } from '../components/domain'
import { ApiError, api } from '../lib/api'
import { formatCzk, formatDate, parseCzk, plural } from '../lib/format'
import type { AdminLease, AdminLeaseRow, ChargeRule, ChargeRuleKind, LeaseStatus } from '../lib/types'
import { useApi } from '../lib/useApi'
import { AdminCharges, AdminPayments } from './AdminLeaseLedger'
import { useSubmit } from '../lib/useSubmit'

const STATUSES: [LeaseStatus, string][] = [
  ['draft', 'Koncept'],
  ['active', 'Aktivní'],
  ['ended', 'Ukončená'],
]

const KINDS: [ChargeRuleKind, string][] = [
  ['rent', 'Nájemné'],
  ['advance', 'Záloha na služby'],
  ['extra_rent', 'Nájemné za další nemovitost'],
]

const kindLabel = (kind: ChargeRuleKind) => KINDS.find(([k]) => k === kind)?.[1] ?? kind
const leaseBase = (orgId: string) => `/api/admin/organizations/${orgId}/leases/`

/** The organization's leases, in its detail. */
export function AdminLeasesSection({ orgId }: { orgId: string }) {
  const { data: leases, error } = useApi<AdminLeaseRow[]>(leaseBase(orgId))
  return (
    <section aria-labelledby="leases-heading" className="space-y-3">
      <h2 id="leases-heading" className="font-display text-xl font-bold">
        Smlouvy
      </h2>
      {!leases ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-24" />
        )
      ) : leases.length === 0 ? (
        <p className="text-muted-foreground">Organizace zatím nemá žádnou smlouvu.</p>
      ) : (
        <Table aria-label="Smlouvy organizace" scrollLabel="Tabulka smluv organizace">
          <TableHeader>
            <TableRow>
              <TableHead>Nemovitost</TableHead>
              <TableHead>Nájemníci</TableHead>
              <TableHead>Období</TableHead>
              <TableHead>Stav</TableHead>
              <TableHead>Platby</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {leases.map((l) => (
              <TableRow key={l.id}>
                <TableCell className="whitespace-normal">
                  <Link
                    to={`/admin/organizace/${orgId}/smlouvy/${l.id}`}
                    className="font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    {l.property_name}
                  </Link>
                  {l.variable_symbol && (
                    <span className="block text-sm text-muted-foreground">VS {l.variable_symbol}</span>
                  )}
                </TableCell>
                <TableCell className="whitespace-normal">{l.tenant_names}</TableCell>
                <TableCell className="tabular">{leasePeriod(l)}</TableCell>
                <TableCell>
                  <LeaseStatusBadge lease={l} />
                </TableCell>
                <TableCell className="whitespace-normal">
                  <DebtBadge outstanding={l.outstanding} overdue={l.overdue} />
                  <span className="block text-sm text-muted-foreground">
                    {l.charges} {plural(l.charges, 'předpis', 'předpisy', 'předpisů')}
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  )
}

export function AdminLeasePage() {
  const { orgId, leaseId } = useParams()
  const url = `${leaseBase(orgId!)}${leaseId}/`
  const { data: lease, error, reload } = useApi<AdminLease>(url, 'Smlouva neexistuje.')
  const [message, setMessage] = useState('')
  const [rule, setRule] = useState<ChargeRule | 'new' | null>(null)
  const [deleting, setDeleting] = useState(false)
  useEffect(() => {
    if (lease) document.title = `${lease.property_name} · Administrace`
  }, [lease])

  const done = (text: string) => {
    setMessage(text)
    void reload()
  }

  return (
    <div className="space-y-6">
      <Link
        to={`/admin/organizace/${orgId}`}
        className="inline-flex min-h-10 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        {lease ? lease.organization.name : 'Organizace'}
      </Link>
      {!lease && (error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />)}
      {lease && (
        <>
          <PageHeader
            title={`${lease.property_name} · ${lease.tenant_names}`}
            description={
              <>
                {leasePeriod(lease)} · <LeaseStatusBadge lease={lease} />
              </>
            }
          />
          {message && <Notice tone="success">{message}</Notice>}
          <LeaseForm key={JSON.stringify(lease)} lease={lease} url={url} onDone={done} />

          <Panel aria-labelledby="balance-heading" className="space-y-3">
            <h2 id="balance-heading" className="font-display text-xl font-bold">
              Saldo a historie
            </h2>
            <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-muted-foreground">Předepsáno</dt>
              <dd>
                <Amount value={lease.balance.charged} /> ({lease.history.charges}{' '}
                {plural(lease.history.charges, 'předpis', 'předpisy', 'předpisů')})
              </dd>
              <dt className="text-muted-foreground">Zaplaceno</dt>
              <dd>
                <Amount value={lease.balance.paid} /> ({lease.history.payments}{' '}
                {plural(lease.history.payments, 'platba', 'platby', 'plateb')}, z banky {lease.history.bank_payments})
              </dd>
              <dt className="text-muted-foreground">Saldo</dt>
              <dd className="font-semibold">
                {lease.balance.balance > 0
                  ? `Dluh ${formatCzk(lease.balance.balance)}`
                  : lease.balance.balance < 0
                    ? `Přeplatek ${formatCzk(-lease.balance.balance)}`
                    : 'Vyrovnáno'}
                {lease.balance.overdue > 0 && `, po splatnosti ${formatCzk(lease.balance.overdue)}`}
              </dd>
              <dt className="text-muted-foreground">Další</dt>
              <dd>
                jistina {lease.history.deposits}, dokumenty {lease.history.documents}, dodatky{' '}
                {lease.history.amendments}, upomínky {lease.history.reminders}
              </dd>
            </dl>
          </Panel>

          <AdminCharges url={url} onDone={done} />
          <AdminPayments url={url} onDone={done} />

          <section aria-labelledby="items-heading" className="space-y-3">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 id="items-heading" className="font-display text-xl font-bold">
                  Položky smlouvy
                </h2>
                <p className="text-sm text-muted-foreground">
                  Z položek se každý měsíc vystavují předpisy. Úprava se dodatkem neeviduje a vystavené předpisy nemění.
                </p>
              </div>
              <Button variant="secondary" onClick={() => setRule('new')}>
                <Plus aria-hidden="true" />
                Přidat položku
              </Button>
            </div>
            <Table aria-label="Položky smlouvy" scrollLabel="Tabulka položek smlouvy">
              <TableHeader>
                <TableRow>
                  <TableHead>Položka</TableHead>
                  <TableHead className="text-right">Částka</TableHead>
                  <TableHead>Platnost</TableHead>
                  <TableHead>
                    <span className="sr-only">Akce</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {lease.charge_rules.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="whitespace-normal">
                      <span className="block font-semibold">{r.label}</span>
                      <span className="block text-sm text-muted-foreground">{kindLabel(r.kind)}</span>
                    </TableCell>
                    <TableCell className="text-right">
                      <Amount value={r.amount} />
                    </TableCell>
                    <TableCell className="tabular">
                      {formatDate(r.valid_from)} – {r.valid_to ? formatDate(r.valid_to) : 'dosud'}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={`Upravit ${r.label}`} onClick={() => setRule(r)}>
                        <Pencil aria-hidden="true" />
                        Upravit
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </section>

          <Panel aria-labelledby="delete-heading" className="space-y-3">
            <h2 id="delete-heading" className="font-display text-xl font-bold">
              Smazání smlouvy
            </h2>
            <p className="text-muted-foreground">
              Smaže smlouvu i s celou historií. Avíza přiřazená k jejím platbám se vrátí do fronty ke kontrole.
            </p>
            <Button variant="danger" onClick={() => setDeleting(true)}>
              <Trash2 aria-hidden="true" />
              Smazat smlouvu
            </Button>
          </Panel>

          <RuleDialog lease={lease} url={url} rule={rule} onClose={() => setRule(null)} onDone={done} />
          <DeleteDialog lease={lease} url={url} open={deleting} onClose={() => setDeleting(false)} />
        </>
      )}
    </div>
  )
}

function LeaseForm({ lease, url, onDone }: { lease: AdminLease; url: string; onDone: (text: string) => void }) {
  const { busy, error, errors, run } = useSubmit(onDone)
  const [starting, setStarting] = useState(false)
  const [startError, setStartError] = useState('')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    void run(async () => {
      await api(url, {
        method: 'PATCH',
        json: {
          property: text('property'),
          start_date: text('start_date'),
          end_date: text('end_date') || null,
          status: text('status'),
          due_day: Number(text('due_day')),
          variable_symbol: text('variable_symbol'),
          bank_account: text('bank_account'),
          payment_reference: text('payment_reference'),
        },
      })
      return 'Smlouva je uložená.'
    })
  }

  async function start() {
    setStarting(true)
    setStartError('')
    try {
      await api(`${url}start/`, { method: 'POST', json: {} })
      onDone('Nájem je spuštěný, předpisy jsou vystavené.')
    } catch (e) {
      setStartError(e instanceof ApiError ? e.message : 'Nájem se nepodařilo spustit.')
    } finally {
      setStarting(false)
    }
  }

  return (
    <Panel aria-labelledby="lease-heading" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="lease-heading" className="font-display text-xl font-bold">
            Údaje smlouvy
          </h2>
          <p className="text-sm text-muted-foreground">
            Začátek, nemovitost i stav jde změnit i s vystavenými předpisy. Položky s platností od začátku se posunou s
            ním.
          </p>
        </div>
        {lease.status === 'draft' && (
          <Button variant="secondary" disabled={starting} onClick={() => void start()}>
            <Play aria-hidden="true" />
            Spustit nájem
          </Button>
        )}
      </div>
      {(error || startError) && <Notice tone="danger">{error || startError}</Notice>}
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label="Nemovitost"
          name="property"
          id="admin-lease-property"
          defaultValue={lease.property}
          error={errors.property}
        >
          {lease.properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Stav"
          name="status"
          id="admin-lease-status"
          defaultValue={lease.status}
          error={errors.status}
        >
          {STATUSES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <Field
          label="Začátek"
          name="start_date"
          id="admin-lease-start"
          type="date"
          required
          defaultValue={lease.start_date}
          error={errors.start_date}
        />
        <Field
          label="Konec"
          name="end_date"
          id="admin-lease-end"
          type="date"
          defaultValue={lease.end_date ?? ''}
          error={errors.end_date}
        />
        <Field
          label="Den splatnosti"
          name="due_day"
          id="admin-lease-due"
          type="number"
          min={1}
          max={31}
          required
          defaultValue={lease.due_day}
          error={errors.due_day}
        />
        <Field
          label="Variabilní symbol"
          name="variable_symbol"
          id="admin-lease-vs"
          inputMode="numeric"
          defaultValue={lease.variable_symbol}
          error={errors.variable_symbol}
        />
        <Field
          label="Cílový účet"
          name="bank_account"
          id="admin-lease-account"
          defaultValue={lease.bank_account}
          error={errors.bank_account}
        />
        <Field
          label="Zpráva pro příjemce"
          name="payment_reference"
          id="admin-lease-reference"
          defaultValue={lease.payment_reference}
          error={errors.payment_reference}
        />
        <div className="sm:col-span-2">
          <Button type="submit" disabled={busy}>
            Uložit smlouvu
          </Button>
        </div>
      </form>
    </Panel>
  )
}

function RuleDialog({
  lease,
  url,
  rule,
  onClose,
  onDone,
}: {
  lease: AdminLease
  url: string
  rule: ChargeRule | 'new' | null
  onClose: () => void
  onDone: (text: string) => void
}) {
  const existing = rule && rule !== 'new' ? rule : null
  const { busy, error, errors, setErrors, run } = useSubmit((text) => {
    onClose()
    onDone(text)
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const amount = parseCzk(text('amount'))
    if (amount === null || amount <= 0) {
      setErrors({ amount: 'Zadejte kladnou částku v Kč, např. 25 000.' })
      return
    }
    const json = {
      label: text('label'),
      kind: text('kind'),
      amount,
      valid_from: text('valid_from'),
      valid_to: text('valid_to') || null,
    }
    void run(async () => {
      if (existing) {
        await api(`${url}rules/${existing.id}/`, { method: 'PATCH', json })
        return `Položka ${json.label} je uložená.`
      }
      await api(`${url}rules/`, { method: 'POST', json })
      return `Položka ${json.label} je přidaná.`
    })
  }

  function remove() {
    if (!existing) return
    void run(async () => {
      await api(`${url}rules/${existing.id}/`, { method: 'DELETE' })
      return `Položka ${existing.label} je smazaná.`
    })
  }

  return (
    <Dialog open={rule !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{existing ? `Upravit ${existing.label}` : 'Nová položka'}</DialogTitle>
          <DialogDescription>
            Změna platí pro předpisy vystavené od teď. Už vystavené předpisy zůstávají, ty se opravují zvlášť.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <form key={existing?.id ?? 'new'} onSubmit={submit} className="space-y-4" noValidate>
          <Field
            label="Popis"
            name="label"
            id="rule-label"
            required
            defaultValue={existing?.label ?? ''}
            error={errors.label}
          />
          <SelectField
            label="Druh"
            name="kind"
            id="rule-kind"
            defaultValue={existing?.kind ?? 'rent'}
            error={errors.kind}
          >
            {KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          <Field
            label="Částka (Kč)"
            name="amount"
            id="rule-amount"
            inputMode="decimal"
            required
            defaultValue={existing ? String(existing.amount / 100).replace('.', ',') : ''}
            error={errors.amount}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Platí od"
              name="valid_from"
              id="rule-from"
              type="date"
              required
              defaultValue={existing?.valid_from ?? lease.start_date}
              error={errors.valid_from}
            />
            <Field
              label="Platí do"
              name="valid_to"
              id="rule-to"
              type="date"
              defaultValue={existing?.valid_to ?? ''}
              error={errors.valid_to}
            />
          </div>
          <DialogFooter className="sm:justify-between">
            {existing ? (
              <Button type="button" variant="danger" disabled={busy} onClick={remove}>
                <Trash2 aria-hidden="true" />
                Smazat položku
              </Button>
            ) : (
              <span />
            )}
            <div className="flex flex-wrap gap-2">
              <DialogClose asChild>
                <Button type="button" variant="secondary">
                  Zrušit
                </Button>
              </DialogClose>
              <Button type="submit" disabled={busy}>
                Uložit položku
              </Button>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteDialog({
  lease,
  url,
  open,
  onClose,
}: {
  lease: AdminLease
  url: string
  open: boolean
  onClose: () => void
}) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const h = lease.history

  async function remove() {
    setBusy(true)
    setError('')
    try {
      await api(url, { method: 'DELETE' })
      navigate(`/admin/organizace/${lease.organization.id}`, {
        state: { message: `Smlouva ${lease.property_name} · ${lease.tenant_names} je smazaná.` },
      })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Smlouvu se nepodařilo smazat.')
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Smazat smlouvu?</DialogTitle>
          <DialogDescription>
            {lease.property_name} · {lease.tenant_names}, {leasePeriod(lease)}. Smazání nejde vrátit.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <div className="space-y-2">
          <p>Spolu se smlouvou zmizí:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              {h.charges} {plural(h.charges, 'předpis', 'předpisy', 'předpisů')} za {formatCzk(h.charged)}
            </li>
            <li>
              {h.payments} {plural(h.payments, 'platba', 'platby', 'plateb')} za {formatCzk(h.paid)}
              {h.bank_payments > 0 && ` (${h.bank_payments} z banky, avíza se vrátí ke kontrole)`}
            </li>
            <li>
              jistina {h.deposits}, dokumenty {h.documents}, dodatky {h.amendments}, upomínky {h.reminders}
            </li>
          </ul>
        </div>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Zrušit</Button>
          </DialogClose>
          <Button variant="danger" disabled={busy} onClick={() => void remove()}>
            Smazat smlouvu i s historií
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

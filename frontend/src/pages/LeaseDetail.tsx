import { QRCodeSVG } from 'qrcode.react'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { TenantLinks } from '../components/domain'
import { Check, ChevronRight, Copy } from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Checkbox } from '@/components/ui/checkbox'
import { useBreadcrumbs } from '../components/Layout'
import { PageSkeleton } from '../components/skeletons'
import { FormShell } from '../components/forms'
import { useSubmit } from '../lib/useSubmit'
import { LeaseTerms } from '../components/LeaseTerms'
import { LeaseDocuments } from '../components/LeaseDocuments'
import { Amount, Button, Field, Notice, Panel, StatusBadge } from '../components/app-ui'
import { ApiError, api } from '../lib/api'
import { formatCzk, formatDate, formatMonth, parseCzk, todayIso } from '../lib/format'
import type { Balance, Lease, MonthStatus, StartPreview } from '../lib/types'
import { useSession } from '../session'

type Form = 'payment' | 'generate' | 'charge' | null

export function LeaseDetail() {
  const { organization } = useSession()
  const { leaseId } = useParams()
  const base = `/api/orgs/${organization?.id}/leases/${leaseId}/`
  const [lease, setLease] = useState<Lease | null>(null)
  const [balance, setBalance] = useState<Balance | null>(null)
  const [loadError, setLoadError] = useState('')
  const [open, setOpen] = useState<Form>(null)
  const location = useLocation()
  const [message, setMessage] = useState<string>(
    (location.state as { message?: string } | null)?.message ?? '',
  )
  const navigate = useNavigate()
  const firstTenant = lease?.tenant_list[0]
  useBreadcrumbs([
    { label: 'Nájemníci', to: '/najemnici' },
    ...(firstTenant ? [{ label: firstTenant.name, to: `/najemnici/${firstTenant.id}` }] : []),
    { label: lease ? `Smlouva ${lease.property_name}` : 'Smlouva' },
  ])

  // A message passed by the previous page is shown once, not again after a reload.
  useEffect(() => {
    if (location.state) navigate(location.pathname, { replace: true, state: null })
  }, [location.state, location.pathname, navigate])

  const reload = useCallback(async () => {
    try {
      const [l, b] = await Promise.all([api<Lease>(base), api<Balance>(`${base}charges/balance/`)])
      setLease(l)
      setBalance(b)
      setLoadError('')
    } catch (error) {
      setLoadError(
        error instanceof ApiError && error.status === 404
          ? 'Smlouva neexistuje nebo k ní nemáte přístup.'
          : 'Smlouvu se nepodařilo načíst.',
      )
    }
  }, [base])

  useEffect(() => {
    if (organization) reload()
  }, [organization, reload])

  const done = async (text: string) => {
    setOpen(null)
    setMessage(text)
    await reload()
  }

  if (loadError)
    return (
      <div className="space-y-4">
        <Notice tone="danger">{loadError}</Notice>
        <Button variant="secondary" onClick={reload}>
          Zkusit znovu
        </Button>
      </div>
    )
  if (!lease || !balance) return <PageSkeleton panels={3} />

  const current = balance.history.find((row) => row.remaining > 0) ?? balance.history[0]
  const status: MonthStatus | null =
    balance.outstanding === 0 ? (balance.history.length ? 'paid' : null) : (current?.status ?? 'due')

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold tracking-tight sm:text-[2rem]">{lease.property_name}</h1>
          <p className="text-muted-foreground">
            <TenantLinks tenants={lease.tenant_list} /> ·{' '}
            <Link to={`/nemovitosti/${lease.property}`} className="hover:underline">
              {lease.address || 'Detail nemovitosti'}
            </Link>
          </p>
        </div>
        <Button onClick={() => setOpen(open === 'payment' ? null : 'payment')}>
          Zaznamenat platbu
        </Button>
      </header>

      {message && <Notice tone="success">{message}</Notice>}

      {lease.status === 'draft' && <DraftPanel base={base} onStarted={done} />}

      {open === 'payment' && (
        <PaymentForm orgId={organization!.id} lease={lease} onDone={done} onCancel={() => setOpen(null)} />
      )}

      <Panel className="grid gap-6 sm:grid-cols-[1fr_auto_1fr]">
        <div>
          <p className="text-muted-foreground">{balance.credit ? 'Přeplatek' : 'Zbývá uhradit'}</p>
          <p className="my-2 font-display text-4xl font-extrabold">
            <Amount value={balance.credit || balance.outstanding} />
          </p>
          {status && <StatusBadge status={status} />}
        </div>
        <div className="hidden w-px bg-border sm:block" />
        <dl className="grid grid-cols-[1fr_auto] gap-y-2 self-center [&>dd]:pl-6">
          <dt>Předepsáno celkem</dt>
          <dd className="text-right font-semibold">
            <Amount value={balance.charged} />
          </dd>
          <dt>Uhrazeno celkem</dt>
          <dd className="text-right font-semibold">
            <Amount value={balance.paid} />
          </dd>
          {balance.overdue > 0 && (
            <>
              <dt>Z toho po splatnosti</dt>
              <dd className="text-right font-semibold text-danger-fg">
                <Amount value={balance.overdue} />
              </dd>
            </>
          )}
          <dt className="border-t border-border pt-2">Nejbližší splatnost</dt>
          <dd className="border-t border-border pt-2 text-right font-semibold tabular">
            {balance.next_due ? formatDate(balance.next_due.date) : '—'}
          </dd>
        </dl>
      </Panel>

      {balance.qr_payment && <PaymentInfo lease={lease} balance={balance} />}

      <Panel>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-2xl font-bold">Historie po měsících</h2>
          <div className="flex gap-2">
            {lease.status !== 'draft' && (
              <Button variant="secondary" onClick={() => setOpen(open === 'generate' ? null : 'generate')}>
                Vystavit předpis
              </Button>
            )}
            <Button variant="secondary" onClick={() => setOpen(open === 'charge' ? null : 'charge')}>
              Jiná položka
            </Button>
          </div>
        </div>
        {open === 'generate' && <GenerateForm base={base} onDone={done} onCancel={() => setOpen(null)} />}
        {open === 'charge' && <ChargeForm base={base} onDone={done} onCancel={() => setOpen(null)} />}
        {balance.history.length === 0 ? (
          <p className="mt-4 text-muted-foreground">Zatím nejsou vystavené žádné předpisy.</p>
        ) : (
          <History balance={balance} />
        )}
      </Panel>

      <LeaseTerms orgId={organization!.id} lease={lease} onChanged={done} />

      <Payments orgId={organization!.id} balance={balance} onDone={done} />

      <LeaseDocuments base={base} contact={lease.contact_detail} />

      {balance.deposits.length > 0 && (
        <Panel>
          <h2 className="font-display text-2xl font-bold">Jistota</h2>
          <p className="text-sm text-muted-foreground">Jistota se nezapočítává do zůstatku nájmu.</p>
          <ul className="mt-3 space-y-1">
            {balance.deposits.map((d) => (
              <li key={d.id} className="flex justify-between gap-4">
                <span>
                  {d.status === 'returned'
                    ? `Vrácena ${formatDate(d.returned_on!)}`
                    : d.status === 'received'
                      ? `Přijata ${formatDate(d.received_on!)}`
                      : 'Čeká na úhradu'}
                </span>
                <Amount value={d.amount} className="font-semibold" />
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  )
}

function History({ balance }: { balance: Balance }) {
  return (
    <div className="mt-4 overflow-hidden rounded-lg ring-1 ring-border">
      <Table>
        <TableHeader className="bg-muted/60">
          <TableRow>
            <TableHead className="pl-3">Období</TableHead>
            <TableHead className="hidden text-right sm:table-cell">Předepsáno</TableHead>
            <TableHead className="text-right">Uhrazeno</TableHead>
            <TableHead className="hidden pr-3 sm:table-cell">Stav</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {balance.history.map((row) => (
            <TableRow key={row.period} className="align-top hover:bg-transparent">
              <TableCell className="py-3 pl-3 whitespace-normal">
                <Collapsible>
                  <CollapsibleTrigger className="group flex items-center gap-1 font-medium whitespace-nowrap">
                    <ChevronRight
                      aria-hidden="true"
                      className="size-4 text-muted-foreground transition-transform group-data-[state=open]:rotate-90"
                    />
                    {formatMonth(row.period)}
                  </CollapsibleTrigger>
                  <CollapsibleContent>
                    <ul className="mt-2 space-y-1 pl-5 text-sm text-muted-foreground">
                      {row.items.map((item) => (
                        <li key={item.id} className="flex justify-between gap-4">
                          <span>{item.label}</span>
                          <Amount value={item.amount} />
                        </li>
                      ))}
                      <li>Splatnost {formatDate(row.due_date)}</li>
                    </ul>
                  </CollapsibleContent>
                </Collapsible>
                <div className="mt-2 pl-5 sm:hidden">
                  <StatusBadge status={row.status} />
                </div>
              </TableCell>
              <TableCell className="hidden py-3 text-right sm:table-cell">
                <Amount value={row.charged} />
              </TableCell>
              <TableCell className="py-3 text-right">
                <Amount value={row.paid} className="font-medium" />
                <p className="text-sm text-muted-foreground sm:hidden">
                  z <Amount value={row.charged} />
                </p>
              </TableCell>
              <TableCell className="hidden py-3 pr-3 sm:table-cell">
                <StatusBadge status={row.status} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function Copyable({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="flex items-center justify-between gap-2">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-2 font-semibold tabular">
        {value}
        <Button
          type="button"
          variant="ghost"
          size="xs"
          className="text-primary"
          aria-label={`Zkopírovat ${label.toLowerCase()}`}
          onClick={() => navigator.clipboard?.writeText(value).then(() => setCopied(true))}
        >
          {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
          {copied ? 'Zkopírováno' : 'Kopírovat'}
        </Button>
      </dd>
    </div>
  )
}

function PaymentInfo({ lease, balance }: { lease: Lease; balance: Balance }) {
  return (
    <Panel className="flex flex-wrap items-center gap-6">
      <QRCodeSVG value={balance.qr_payment!} size={152} role="img" aria-label="QR platba" />
      <div className="min-w-64 flex-1">
        <h2 className="font-display text-xl font-bold">Platební údaje</h2>
        <dl className="mt-2 space-y-1">
          <Copyable label="Účet" value={lease.bank_account} />
          {lease.variable_symbol && <Copyable label="Variabilní symbol" value={lease.variable_symbol} />}
          <Copyable label="Částka" value={formatCzk(balance.outstanding)} />
        </dl>
      </div>
    </Panel>
  )
}

function PaymentForm({
  orgId,
  lease,
  onDone,
  onCancel,
}: {
  orgId: string
  lease: Lease
  onDone: (msg: string) => void
  onCancel: () => void
}) {
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = parseCzk(String(form.get('amount')))
    if (amount === null || amount <= 0) {
      setErrors({ amount: 'Zadejte kladnou částku, například 20 000.' })
      return
    }
    run(async () => {
      await api(`/api/orgs/${orgId}/payments/`, {
        method: 'POST',
        json: {
          lease: lease.id,
          received_on: form.get('received_on'),
          amount,
          variable_symbol: form.get('variable_symbol'),
          note: form.get('note'),
        },
      })
      return `Platba ${formatCzk(amount)} je zaznamenaná.`
    })
  }
  return (
    <Panel>
      <FormShell title="Přijatá platba" onSubmit={submit} onCancel={onCancel} busy={busy} error={error}>
        <Field label="Datum přijetí" name="received_on" type="date" defaultValue={todayIso()} required error={errors.received_on} />
        <Field label="Částka (Kč)" name="amount" inputMode="decimal" required error={errors.amount} />
        <Field label="Variabilní symbol" name="variable_symbol" defaultValue={lease.variable_symbol} error={errors.variable_symbol} />
        <Field label="Poznámka" name="note" error={errors.note} />
      </FormShell>
    </Panel>
  )
}

function GenerateForm({ base, onDone, onCancel }: { base: string; onDone: (m: string) => void; onCancel: () => void }) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const period = String(new FormData(event.currentTarget).get('period'))
    run(async () => {
      const result = await api<{ created: number }>(`${base}charges/generate/`, {
        method: 'POST',
        json: { period },
      })
      return result.created
        ? `Předpis za ${formatMonth(`${period}-01`).toLowerCase()} je vystavený.`
        : `Předpis za ${formatMonth(`${period}-01`).toLowerCase()} už existoval, nic nového nevzniklo.`
    })
  }
  return (
    <FormShell title="Vystavit měsíční předpis" onSubmit={submit} onCancel={onCancel} busy={busy} error={error}>
      <Field label="Měsíc" name="period" type="month" defaultValue={todayIso().slice(0, 7)} required error={errors.period} />
    </FormShell>
  )
}

function ChargeForm({ base, onDone, onCancel }: { base: string; onDone: (m: string) => void; onCancel: () => void }) {
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = parseCzk(String(form.get('amount')))
    if (amount === null || amount <= 0) {
      setErrors({ amount: 'Zadejte kladnou částku.' })
      return
    }
    run(async () => {
      await api(`${base}charges/`, {
        method: 'POST',
        json: {
          kind: form.get('kind'),
          label: form.get('label'),
          due_date: form.get('due_date'),
          amount,
          note: form.get('note'),
        },
      })
      return 'Položka je přidaná.'
    })
  }
  return (
    <FormShell title="Jiná položka k úhradě" onSubmit={submit} onCancel={onCancel} busy={busy} error={error}>
      <div className="flex flex-col gap-1">
        <label htmlFor="kind" className="text-sm font-medium">
          Typ
        </label>
        <select id="kind" name="kind" className="min-h-11 rounded-[8px] border border-input bg-card px-3">
          <option value="one_off">Jednorázová položka</option>
          <option value="opening_balance">Počáteční dluh</option>
        </select>
      </div>
      <Field label="Popis" name="label" required error={errors.label} />
      <Field label="Částka (Kč)" name="amount" inputMode="decimal" required error={errors.amount} />
      <Field label="Splatnost" name="due_date" type="date" defaultValue={todayIso()} required error={errors.due_date} />
      <Field label="Podklad / poznámka" name="note" error={errors.note} />
    </FormShell>
  )
}

function Payments({ orgId, balance, onDone }: { orgId: string; balance: Balance; onDone: (m: string) => void }) {
  const [cancelling, setCancelling] = useState<Balance['payments'][number] | null>(null)
  return (
    <Panel aria-labelledby="payments-heading">
      <h2 id="payments-heading" className="font-display text-2xl font-bold">
        Přijaté platby
      </h2>
      {balance.payments.length === 0 ? (
        <p className="mt-2 text-muted-foreground">Zatím žádné platby.</p>
      ) : (
        <ul className="mt-3 divide-y divide-border">
          {balance.payments.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span className={p.cancelled_at ? 'text-muted-foreground line-through' : ''}>
                {formatDate(p.received_on)}
                {p.note && ` · ${p.note}`}
              </span>
              <span className="flex items-center gap-4">
                <Amount value={p.amount} className={`font-semibold ${p.cancelled_at ? 'line-through' : ''}`} />
                {p.cancelled_at ? (
                  <span className="text-sm text-muted-foreground">Storno: {p.cancel_reason}</span>
                ) : (
                  <Button variant="ghost" size="sm" className="text-primary" onClick={() => setCancelling(p)}>
                    Stornovat
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      <CancelPaymentDialog
        orgId={orgId}
        payment={cancelling}
        onClose={() => setCancelling(null)}
        onDone={(msg) => {
          setCancelling(null)
          onDone(msg)
        }}
      />
    </Panel>
  )
}

function CancelPaymentDialog({
  orgId,
  payment,
  onClose,
  onDone,
}: {
  orgId: string
  payment: Balance['payments'][number] | null
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const reason = String(new FormData(event.currentTarget).get('reason')).trim()
    if (!reason) {
      setErrors({ reason: 'Uveďte důvod storna.' })
      return
    }
    run(async () => {
      await api(`/api/orgs/${orgId}/payments/${payment!.id}/cancel/`, { method: 'POST', json: { reason } })
      return 'Platba je stornovaná.'
    })
  }
  return (
    <Dialog open={payment !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Stornovat platbu</DialogTitle>
            <DialogDescription>
              {payment && `${formatDate(payment.received_on)} · ${formatCzk(payment.amount)}. `}
              Platba zůstane v historii přeškrtnutá a přestane se započítávat do zůstatku.
            </DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <div className="grid gap-1.5">
            <Label htmlFor="cancel-reason">Důvod storna</Label>
            <Textarea
              id="cancel-reason"
              name="reason"
              aria-invalid={Boolean(errors.reason) || undefined}
              aria-describedby={errors.reason ? 'cancel-reason-error' : undefined}
            />
            {errors.reason && (
              <p id="cancel-reason-error" className="text-sm text-danger-fg">
                {errors.reason}
              </p>
            )}
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="secondary">
                Zpět
              </Button>
            </DialogClose>
            <Button type="submit" disabled={busy} className="bg-destructive hover:bg-destructive/90">
              {busy ? 'Stornuji…' : 'Stornovat platbu'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** A draft is not running yet: no charges. Starting it issues what should already exist. */
function DraftPanel({ base, onStarted }: { base: string; onStarted: (msg: string) => Promise<void> }) {
  const [preview, setPreview] = useState<StartPreview | null>(null)
  const [past, setPast] = useState(true)
  const [loading, setLoading] = useState(false)
  const { busy, error, run } = useSubmit(async (msg: string) => {
    setPreview(null)
    await onStarted(msg)
  })
  async function openDialog() {
    setLoading(true)
    try {
      setPast(true)
      setPreview(await api<StartPreview>(`${base}start/`))
    } finally {
      setLoading(false)
    }
  }
  function start() {
    run(async () => {
      await api(`${base}start/`, { method: 'POST', json: { past } })
      const months = issued
      return months.length
        ? `Nájem běží. Vystavené předpisy: ${months.map((m) => formatMonth(m.period).toLowerCase()).join(' a ')}.`
        : 'Nájem běží. Předpisy začnou vznikat měsíc před jeho začátkem.'
    })
  }
  const pastMonths = preview?.months.filter((m) => m.past) ?? []
  const issued = preview?.months.filter((m) => past || !m.past) ?? []
  return (
    <Panel className="flex flex-wrap items-center justify-between gap-4">
      <div className="max-w-prose">
        <h2 className="font-display text-xl font-bold">Koncept smlouvy</h2>
        <p className="text-muted-foreground">
          Nájem ještě neběží a předpisy se nevystavují. Smlouvu můžete upravit, poslat nájemníkovi k náhledu a podepsat.
          Až bude vše hotové, nájem spusťte.
        </p>
      </div>
      <Button onClick={openDialog} disabled={loading}>
        {loading ? 'Načítám…' : 'Spustit nájem'}
      </Button>
      <Dialog open={preview !== null} onOpenChange={(open) => !open && setPreview(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Spustit nájem</DialogTitle>
            <DialogDescription>
              Smlouva začne platit a začnou se k ní vystavovat předpisy. Začátek a nemovitost už pak nepůjde změnit.
            </DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          {pastMonths.length > 0 && (
            <div className="grid gap-1">
              <div className="flex min-h-11 items-center gap-2">
                <Checkbox
                  id="start-past"
                  checked={past}
                  onCheckedChange={(v) => setPast(v === true)}
                  aria-describedby="start-past-help"
                />
                <Label htmlFor="start-past" className="text-base font-normal">
                  Vystavit i uplynulé měsíce
                </Label>
              </div>
              <p id="start-past-help" className="text-sm text-muted-foreground">
                Nájem začal před tímto měsícem. Vypněte, pokud za uplynulé měsíce už bylo zaplaceno mimo aplikaci.
              </p>
            </div>
          )}
          {issued.length > 0 ? (
            <div className="grid gap-2">
              <p className="font-semibold">Hned se vystaví:</p>
              <ul className="grid gap-1">
                {issued.map((m) => (
                  <li key={m.period} className="flex justify-between gap-4">
                    <span>
                      Za {formatMonth(m.period).toLowerCase()}, splatné {formatDate(m.due_date)}
                    </span>
                    <Amount value={m.amount} />
                  </li>
                ))}
              </ul>
              <p className="text-sm text-muted-foreground">Další měsíce se vystavují samy vždy 1. dne předchozího měsíce.</p>
            </div>
          ) : (
            <p>Hned se nevystaví žádný předpis. První vznikne 1. dne měsíce před začátkem nájmu.</p>
          )}
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="secondary">
                Zpět
              </Button>
            </DialogClose>
            <Button type="button" onClick={start} disabled={busy}>
              {busy ? 'Spouštím…' : 'Spustit nájem'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  )
}

import { QRCodeSVG } from 'qrcode.react'
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'
import { Amount, Button, Field, Notice, Panel, StatusBadge } from '../components/ui'
import { ApiError, api, fieldErrors } from '../lib/api'
import { formatCzk, formatDate, formatMonth, parseCzk, todayIso } from '../lib/format'
import type { Balance, Lease, MonthStatus } from '../lib/types'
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
  const [message, setMessage] = useState('')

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
  if (!lease || !balance) return <p className="text-muted-foreground">Načítám…</p>

  const current = balance.history.find((row) => row.remaining > 0) ?? balance.history[0]
  const status: MonthStatus | null =
    balance.outstanding === 0 ? (balance.history.length ? 'paid' : null) : (current?.status ?? 'due')

  return (
    <div className="space-y-6">
      <nav aria-label="Drobečková navigace" className="text-muted-foreground">
        <Link to="/smlouvy" className="hover:underline">
          Smlouvy
        </Link>{' '}
        / <span className="text-foreground">{lease.unit_label}</span>
      </nav>

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold sm:text-4xl">{lease.unit_label}</h1>
          <p className="text-muted-foreground">
            {lease.tenant_names}
            {lease.address && ` · ${lease.address}`}
          </p>
        </div>
        <Button onClick={() => setOpen(open === 'payment' ? null : 'payment')}>
          Zaznamenat platbu
        </Button>
      </header>

      {message && <Notice tone="success">{message}</Notice>}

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
            <Button variant="secondary" onClick={() => setOpen(open === 'generate' ? null : 'generate')}>
              Vystavit předpis
            </Button>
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

      <Payments orgId={organization!.id} balance={balance} onDone={done} />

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
    <div className="mt-4 overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="bg-background text-sm text-muted-foreground">
            <th className="px-3 py-2 font-medium">Období</th>
            <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">Předepsáno</th>
            <th className="px-3 py-2 text-right font-medium">Uhrazeno</th>
            <th className="hidden px-3 py-2 font-medium sm:table-cell">Stav</th>
          </tr>
        </thead>
        <tbody>
          {balance.history.map((row) => (
            <tr key={row.period} className="border-t border-border align-top">
              <td className="px-3 py-3">
                <details>
                  <summary className="cursor-pointer whitespace-nowrap">{formatMonth(row.period)}</summary>
                  <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
                    {row.items.map((item) => (
                      <li key={item.id} className="flex justify-between gap-4">
                        <span>{item.label}</span>
                        <Amount value={item.amount} />
                      </li>
                    ))}
                    <li>Splatnost {formatDate(row.due_date)}</li>
                  </ul>
                </details>
                <div className="mt-2 sm:hidden">
                  <StatusBadge status={row.status} />
                </div>
              </td>
              <td className="hidden px-3 py-3 text-right sm:table-cell">
                <Amount value={row.charged} />
              </td>
              <td className="px-3 py-3 text-right">
                <Amount value={row.paid} />
                <p className="text-sm text-muted-foreground sm:hidden">
                  z <Amount value={row.charged} />
                </p>
              </td>
              <td className="hidden px-3 py-3 sm:table-cell">
                <StatusBadge status={row.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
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
        <button
          type="button"
          className="text-sm text-primary underline"
          aria-label={`Zkopírovat ${label.toLowerCase()}`}
          onClick={() => navigator.clipboard?.writeText(value).then(() => setCopied(true))}
        >
          {copied ? 'Zkopírováno' : 'Kopírovat'}
        </button>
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

function FormShell({
  title,
  onSubmit,
  onCancel,
  busy,
  error,
  children,
}: {
  title: string
  onSubmit: (e: FormEvent<HTMLFormElement>) => void
  onCancel: () => void
  busy: boolean
  error: string
  children: ReactNode
}) {
  return (
    <form onSubmit={onSubmit} className="mt-4 space-y-4 rounded-[12px] border border-border bg-surface p-4" noValidate>
      <h3 className="font-display text-lg font-bold">{title}</h3>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">{children}</div>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? 'Ukládám…' : 'Uložit'}
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Zrušit
        </Button>
      </div>
    </form>
  )
}

function useSubmit(onDone: (msg: string) => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const run = async (action: () => Promise<string>) => {
    setBusy(true)
    setError('')
    setErrors({})
    try {
      onDone(await action())
    } catch (e) {
      const fields = fieldErrors(e)
      setErrors(fields)
      setError(e instanceof Error && !Object.keys(fields).length ? e.message : fields.detail ?? 'Zkontrolujte zvýrazněná pole.')
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, errors, setErrors, run }
}

function PaymentForm({
  orgId,
  lease,
  onDone,
  onCancel,
}: {
  orgId: number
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
        <select id="kind" name="kind" className="min-h-11 rounded-[8px] border border-input-border bg-surface px-3">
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

function Payments({ orgId, balance, onDone }: { orgId: number; balance: Balance; onDone: (m: string) => void }) {
  const [error, setError] = useState('')
  async function cancel(id: number) {
    const reason = window.prompt('Důvod storna platby')
    if (!reason) return
    try {
      await api(`/api/orgs/${orgId}/payments/${id}/cancel/`, { method: 'POST', json: { reason } })
      onDone('Platba je stornovaná.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Storno se nepodařilo.')
    }
  }
  return (
    <Panel>
      <h2 className="font-display text-2xl font-bold">Přijaté platby</h2>
      {error && <Notice tone="danger">{error}</Notice>}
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
                  <Button variant="ghost" className="min-h-0 px-2" onClick={() => cancel(p.id)}>
                    Stornovat
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

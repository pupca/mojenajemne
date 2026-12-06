/*
 * Administrace → předpisy a platby smlouvy (#122). Data fixes, more liberal than the app: any
 * charge is edited or deleted, a payment edited, restored after a storno or deleted. Nothing is
 * sent to the tenant. Every answer carries the balance the server recomputed.
 */
import { useState, type FormEvent } from 'react'
import { Pencil, Plus } from 'lucide-react'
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
import { Amount, Button, Field, Notice, SelectField, ToneBadge } from '../components/app-ui'
import { api } from '../lib/api'
import { formatCzk, formatDate, formatMonth, parseCzk, todayIso } from '../lib/format'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'

type ChargeKind = 'rent' | 'advance' | 'extra_rent' | 'one_off' | 'opening_balance'

type AdminCharge = {
  id: string
  rule: string | null
  kind: ChargeKind
  label: string
  period: string | null
  due_date: string
  amount: number
  note: string
}

type AdminPayment = {
  id: string
  source: 'manual' | 'bank'
  from_bank: boolean
  received_on: string
  amount: number
  variable_symbol: string
  counter_account: string
  note: string
  recorded_at: string
  cancelled_at: string | null
  cancel_reason: string
}

const CHARGE_KINDS: [ChargeKind, string][] = [
  ['one_off', 'Jednorázový předpis'],
  ['opening_balance', 'Počáteční dluh'],
  ['rent', 'Nájemné'],
  ['advance', 'Záloha na služby'],
  ['extra_rent', 'Nájemné za další nemovitost'],
]
const chargeKindLabel = (kind: ChargeKind) => CHARGE_KINDS.find(([k]) => k === kind)?.[1] ?? kind

/** "25 000" in the form from 2500000 haléřů. */
const czk = (halere: number) => String(halere / 100).replace('.', ',')

function amountOf(text: string, setErrors: (e: Record<string, string>) => void) {
  const amount = parseCzk(text)
  if (amount === null || amount <= 0) {
    setErrors({ amount: 'Zadejte kladnou částku v Kč, např. 25 000.' })
    return null
  }
  return amount
}

export function AdminCharges({ url, onDone }: { url: string; onDone: (text: string) => void }) {
  const { data, error, reload } = useApi<{ charges: AdminCharge[] }>(`${url}charges/`)
  const [editing, setEditing] = useState<AdminCharge | 'new' | null>(null)
  const generate = useSubmit((text) => {
    void reload()
    onDone(text)
  })

  function issue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const period = String(new FormData(event.currentTarget).get('period'))
    void generate.run(async () => {
      const result = await api<{ created: number }>(`${url}charges/generate/`, {
        method: 'POST',
        json: { period },
      })
      const month = formatMonth(`${period}-01`)
      return result.created
        ? `Za ${month} vystaveno předpisů: ${result.created}.`
        : `Za ${month} nebylo co vystavit, předpisy už existují.`
    })
  }

  return (
    <section aria-labelledby="charges-heading" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="charges-heading" className="font-display text-xl font-bold">
            Předpisy
          </h2>
          <p className="text-sm text-muted-foreground">
            Oprava vystavených předpisů. Nájemníkovi se nic neposílá. Smazaný měsíční předpis za tento nebo příští měsíc
            plánovaná úloha vystaví znovu, takže ho raději upravte.
          </p>
        </div>
        <Button variant="secondary" onClick={() => setEditing('new')}>
          <Plus aria-hidden="true" />
          Nový předpis
        </Button>
      </div>
      <form onSubmit={issue} className="flex flex-wrap items-end gap-3">
        <Field
          label="Vystavit z položek za měsíc"
          name="period"
          id="charges-period"
          type="month"
          required
          defaultValue={todayIso().slice(0, 7)}
          error={generate.errors.period}
        />
        <Button type="submit" variant="secondary" disabled={generate.busy}>
          Vystavit
        </Button>
      </form>
      {generate.error && !generate.errors.period && <Notice tone="danger">{generate.error}</Notice>}
      {!data ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-24" />
        )
      ) : data.charges.length === 0 ? (
        <p className="text-muted-foreground">Smlouva zatím nemá žádný předpis.</p>
      ) : (
        <Table aria-label="Předpisy smlouvy" scrollLabel="Tabulka předpisů smlouvy">
          <TableHeader>
            <TableRow>
              <TableHead>Splatnost</TableHead>
              <TableHead>Předpis</TableHead>
              <TableHead className="text-right">Částka</TableHead>
              <TableHead>
                <span className="sr-only">Akce</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.charges.map((c) => (
              <TableRow key={c.id}>
                <TableCell className="tabular">
                  {formatDate(c.due_date)}
                  {c.period && <span className="block text-sm text-muted-foreground">{formatMonth(c.period)}</span>}
                </TableCell>
                <TableCell className="whitespace-normal">
                  <span className="block font-semibold">{c.label}</span>
                  <span className="block text-sm text-muted-foreground">
                    {chargeKindLabel(c.kind)}
                    {c.note && ` · ${c.note}`}
                  </span>
                </TableCell>
                <TableCell className="text-right">
                  <Amount value={c.amount} />
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Upravit předpis ${c.label} splatný ${formatDate(c.due_date)}`}
                    onClick={() => setEditing(c)}
                  >
                    <Pencil aria-hidden="true" />
                    Upravit
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <ChargeDialog
        url={url}
        charge={editing}
        onClose={() => setEditing(null)}
        onDone={(text) => {
          setEditing(null)
          void reload()
          onDone(text)
        }}
      />
    </section>
  )
}

function ChargeDialog({
  url,
  charge,
  onClose,
  onDone,
}: {
  url: string
  charge: AdminCharge | 'new' | null
  onClose: () => void
  onDone: (text: string) => void
}) {
  const existing = charge && charge !== 'new' ? charge : null
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const amount = amountOf(text('amount'), setErrors)
    if (amount === null) return
    const json = {
      label: text('label'),
      amount,
      due_date: text('due_date'),
      note: text('note'),
      ...(existing ? {} : { kind: text('kind') }),
    }
    void run(async () => {
      if (existing) {
        await api(`${url}charges/${existing.id}/`, { method: 'PATCH', json })
        return `Předpis ${json.label} je uložený.`
      }
      await api(`${url}charges/`, { method: 'POST', json })
      return `Předpis ${json.label} je přidaný.`
    })
  }

  function remove() {
    if (!existing) return
    void run(async () => {
      await api(`${url}charges/${existing.id}/`, { method: 'DELETE' })
      return `Předpis ${existing.label} je smazaný.`
    })
  }

  return (
    <Dialog open={charge !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{existing ? `Upravit předpis ${existing.label}` : 'Nový předpis'}</DialogTitle>
          <DialogDescription>Saldo smlouvy se přepočte. Nájemníkovi se nic neposílá.</DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <form key={existing?.id ?? 'new'} onSubmit={submit} className="space-y-4" noValidate>
          {!existing && (
            <SelectField label="Druh" name="kind" id="charge-kind" defaultValue="one_off" error={errors.kind}>
              {CHARGE_KINDS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </SelectField>
          )}
          <Field
            label="Popis"
            name="label"
            id="charge-label"
            required
            defaultValue={existing?.label ?? ''}
            error={errors.label}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Částka (Kč)"
              name="amount"
              id="charge-amount"
              inputMode="decimal"
              required
              defaultValue={existing ? czk(existing.amount) : ''}
              error={errors.amount}
            />
            <Field
              label="Splatnost"
              name="due_date"
              id="charge-due"
              type="date"
              required
              defaultValue={existing?.due_date ?? todayIso()}
              error={errors.due_date}
            />
          </div>
          <Field
            label="Poznámka"
            name="note"
            id="charge-note"
            defaultValue={existing?.note ?? ''}
            error={errors.note}
          />
          <DialogFooter className="sm:justify-between">
            {existing ? (
              <Button type="button" variant="danger" disabled={busy} onClick={remove}>
                Smazat předpis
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
                Uložit předpis
              </Button>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function AdminPayments({ url, onDone }: { url: string; onDone: (text: string) => void }) {
  const { data, error, reload } = useApi<{ payments: AdminPayment[] }>(`${url}payments/`)
  const [editing, setEditing] = useState<AdminPayment | 'new' | null>(null)

  return (
    <section aria-labelledby="payments-heading" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="payments-heading" className="font-display text-xl font-bold">
            Platby
          </h2>
          <p className="text-sm text-muted-foreground">
            Včetně stornovaných. Avízo smazané nebo stornované platby z banky se vrátí do fronty ke kontrole.
          </p>
        </div>
        <Button variant="secondary" onClick={() => setEditing('new')}>
          <Plus aria-hidden="true" />
          Zapsat platbu
        </Button>
      </div>
      {!data ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-24" />
        )
      ) : data.payments.length === 0 ? (
        <p className="text-muted-foreground">Ke smlouvě zatím není žádná platba.</p>
      ) : (
        <Table aria-label="Platby smlouvy" scrollLabel="Tabulka plateb smlouvy">
          <TableHeader>
            <TableRow>
              <TableHead>Přijato</TableHead>
              <TableHead className="text-right">Částka</TableHead>
              <TableHead>Zdroj</TableHead>
              <TableHead>
                <span className="sr-only">Akce</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.payments.map((p) => (
              <TableRow key={p.id}>
                <TableCell className="tabular">{formatDate(p.received_on)}</TableCell>
                <TableCell className={`text-right ${p.cancelled_at ? 'text-muted-foreground line-through' : ''}`}>
                  <Amount value={p.amount} />
                </TableCell>
                <TableCell className="whitespace-normal">
                  {p.source === 'bank' ? 'Z banky' : 'Ručně'}
                  {p.cancelled_at && (
                    <span className="mt-1 block">
                      <ToneBadge tone="neutral">Stornováno</ToneBadge>{' '}
                      <span className="text-sm text-muted-foreground">{p.cancel_reason}</span>
                    </span>
                  )}
                  {p.note && <span className="block text-sm text-muted-foreground">{p.note}</span>}
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Upravit platbu ${formatCzk(p.amount)} z ${formatDate(p.received_on)}`}
                    onClick={() => setEditing(p)}
                  >
                    <Pencil aria-hidden="true" />
                    Upravit
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <PaymentDialog
        url={url}
        payment={editing}
        onClose={() => setEditing(null)}
        onDone={(text) => {
          setEditing(null)
          void reload()
          onDone(text)
        }}
      />
    </section>
  )
}

function PaymentDialog({
  url,
  payment,
  onClose,
  onDone,
}: {
  url: string
  payment: AdminPayment | 'new' | null
  onClose: () => void
  onDone: (text: string) => void
}) {
  const existing = payment && payment !== 'new' ? payment : null
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)
  const [reason, setReason] = useState('')
  const at = existing ? `${url}payments/${existing.id}/` : ''
  const amountShown = existing ? formatCzk(existing.amount) : ''

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const bank = existing?.source === 'bank'
    const amount = bank ? existing.amount : amountOf(text('amount'), setErrors)
    if (amount === null) return
    const json = { received_on: text('received_on'), note: text('note'), ...(bank ? {} : { amount }) }
    void run(async () => {
      if (existing) {
        await api(at, { method: 'PATCH', json })
        return 'Platba je uložená.'
      }
      await api(`${url}payments/`, { method: 'POST', json })
      return `Platba ${formatCzk(amount)} je zapsaná.`
    })
  }

  const act = (path: string, json: object | undefined, text: string) =>
    void run(async () => {
      await api(`${at}${path}`, { method: path ? 'POST' : 'DELETE', json })
      return text
    })

  return (
    <Dialog
      open={payment !== null}
      onOpenChange={(open) => {
        if (!open) {
          setReason('')
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{existing ? `Platba ${amountShown}` : 'Zapsat platbu'}</DialogTitle>
          <DialogDescription>Saldo smlouvy se přepočte. Nájemníkovi se nic neposílá.</DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <form key={existing?.id ?? 'new'} onSubmit={submit} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Přijato dne"
              name="received_on"
              id="payment-date"
              type="date"
              required
              defaultValue={existing?.received_on ?? todayIso()}
              error={errors.received_on}
            />
            <Field
              label="Částka (Kč)"
              name="amount"
              id="payment-amount"
              inputMode="decimal"
              required
              disabled={existing?.source === 'bank'}
              defaultValue={existing ? czk(existing.amount) : ''}
              error={errors.amount}
            />
          </div>
          {existing?.source === 'bank' && (
            <p className="text-sm text-muted-foreground">Platba přišla z banky, částka odpovídá avízu.</p>
          )}
          <Field
            label="Poznámka"
            name="note"
            id="payment-note"
            defaultValue={existing?.note ?? ''}
            error={errors.note}
          />
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="secondary">
                Zrušit
              </Button>
            </DialogClose>
            <Button type="submit" disabled={busy}>
              Uložit platbu
            </Button>
          </DialogFooter>
        </form>
        {existing && (
          <div className="space-y-3 border-t pt-4">
            {existing.cancelled_at ? (
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-sm">Stornováno: {existing.cancel_reason}</p>
                {existing.source === 'manual' && (
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() => act('restore/', {}, 'Storno platby je zrušené.')}
                  >
                    Zrušit storno
                  </Button>
                )}
              </div>
            ) : (
              <div className="flex flex-wrap items-end gap-3">
                <Field
                  label="Důvod storna"
                  name="reason"
                  id="payment-reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  error={errors.reason}
                />
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() => act('cancel/', { reason }, 'Platba je stornovaná.')}
                >
                  Stornovat
                </Button>
              </div>
            )}
            <Button variant="danger" disabled={busy} onClick={() => act('', undefined, 'Platba je smazaná.')}>
              Smazat platbu
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

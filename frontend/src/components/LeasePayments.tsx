import { QRCodeSVG } from 'qrcode.react'
import { useState, type FormEvent } from 'react'
import { Check, Copy } from 'lucide-react'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { FormShell } from './forms'
import { useSubmit } from '../lib/useSubmit'
import { Amount, Button, Field, Notice, Panel } from './app-ui'
import { api } from '../lib/api'
import { formatCzk, formatDate, parseCzk, todayIso } from '../lib/format'
import type { Balance, Lease } from '../lib/types'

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

export function PaymentInfo({ lease, balance }: { lease: Lease; balance: Balance }) {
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

export function PaymentForm({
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

export function Payments({ orgId, balance, onDone }: { orgId: string; balance: Balance; onDone: (m: string) => void }) {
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

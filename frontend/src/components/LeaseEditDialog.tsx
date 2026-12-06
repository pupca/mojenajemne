import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ApiError, api } from '../lib/api'
import type { Lease } from '../lib/types'
import { useSubmit } from '../lib/useSubmit'
import { Button, Field, Notice } from './app-ui'
import { VariableSymbolField } from './VariableSymbolField'

type Props = {
  orgId: string
  lease: Lease
  open: boolean
  onClose: () => void
  onSaved: (message: string) => Promise<void> | void
}

/** "Upravit smlouvu": dates and payment details; deleting a lease that has no history yet. */
export function LeaseEditDialog({ orgId, lease, open, onClose, onSaved }: Props) {
  const url = `/api/orgs/${orgId}/leases/${lease.id}/`
  const [deleting, setDeleting] = useState(false)
  const close = () => {
    setDeleting(false)
    onClose()
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-lg">
        {deleting ? (
          <DeleteLease url={url} lease={lease} onBack={() => setDeleting(false)} />
        ) : (
          <EditForm
            url={url}
            orgId={orgId}
            lease={lease}
            onCancel={close}
            onDelete={() => setDeleting(true)}
            onSaved={async (message) => {
              close()
              await onSaved(message)
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function Hint({ id, children }: { id: string; children: string }) {
  return (
    <p id={id} className="-mt-2 text-sm text-muted-foreground">
      {children}
    </p>
  )
}

function EditForm({
  url,
  orgId,
  lease,
  onCancel,
  onDelete,
  onSaved,
}: {
  url: string
  orgId: string
  lease: Lease
  onCancel: () => void
  onDelete: () => void
  onSaved: (message: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onSaved)
  const startLock = lease.locks?.start ?? ''

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const payload: Record<string, unknown> = {
      end_date: text('end_date') || null,
      due_day: Number(text('due_day')) || text('due_day'),
      variable_symbol: text('variable_symbol'),
      bank_account: text('bank_account'),
      payment_reference: text('payment_reference'),
    }
    if (!startLock) payload.start_date = text('start_date')
    run(async () => {
      await api<Lease>(url, { method: 'PATCH', json: payload })
      return 'Smlouva je uložená.'
    })
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Upravit smlouvu</DialogTitle>
        <DialogDescription>
          Doba nájmu a platební údaje. Výši nájemného a záloh měňte dodatkem, ať zůstane historie.
        </DialogDescription>
      </DialogHeader>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid gap-4">
          <Field
            label="Začátek nájmu"
            name="start_date"
            id="lease-start"
            type="date"
            defaultValue={lease.start_date}
            disabled={Boolean(startLock)}
            aria-describedby={startLock ? 'lease-start-hint' : undefined}
            error={errors.start_date}
          />
          {startLock && <Hint id="lease-start-hint">{startLock}</Hint>}
        </div>
        <div className="grid gap-4">
          <Field
            label="Konec nájmu"
            name="end_date"
            id="lease-end"
            type="date"
            defaultValue={lease.end_date ?? ''}
            aria-describedby={errors.end_date ? 'lease-end-error' : 'lease-end-hint'}
            error={errors.end_date}
          />
          {!errors.end_date && <Hint id="lease-end-hint">Nepovinné, prázdné = na dobu neurčitou.</Hint>}
        </div>
      </div>
      <Field
        label="Den splatnosti"
        name="due_day"
        id="lease-due-day"
        type="number"
        inputMode="numeric"
        min={1}
        max={31}
        defaultValue={lease.due_day}
        aria-describedby={errors.due_day ? 'lease-due-day-error' : 'lease-due-day-hint'}
        error={errors.due_day}
      />
      {!errors.due_day && (
        <Hint id="lease-due-day-hint">
          Nájem se platí předem, do tohoto dne předchozího měsíce. Platí pro předpisy vystavené od teď.
        </Hint>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <VariableSymbolField
          orgId={orgId}
          id="lease-vs"
          defaultValue={lease.variable_symbol}
          error={errors.variable_symbol}
        />
        <Field
          label="Cílový účet"
          name="bank_account"
          id="lease-account"
          defaultValue={lease.bank_account}
          error={errors.bank_account}
        />
      </div>
      <Field
        label="Platební reference (interní, nepovinné)"
        name="payment_reference"
        id="lease-reference"
        defaultValue={lease.payment_reference}
        error={errors.payment_reference}
      />
      <DialogFooter className="sm:justify-between">
        <Button type="button" variant="ghost" className="text-danger-fg" onClick={onDelete}>
          Smazat smlouvu
        </Button>
        <div className="flex flex-col-reverse gap-2 sm:flex-row">
          <Button type="button" variant="secondary" onClick={onCancel}>
            Zrušit
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? 'Ukládám…' : 'Uložit'}
          </Button>
        </div>
      </DialogFooter>
    </form>
  )
}

function DeleteLease({ url, lease, onBack }: { url: string; lease: Lease; onBack: () => void }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const blocked = lease.locks?.delete ?? ''

  async function remove() {
    setBusy(true)
    setError('')
    try {
      await api(url, { method: 'DELETE' })
      navigate('/nemovitosti', {
        state: { message: `Smlouva na ${lease.property_name} (${lease.tenant_names}) je smazaná.` },
      })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Smlouvu se nepodařilo smazat.')
      setBusy(false)
    }
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Smazat smlouvu?</DialogTitle>
        <DialogDescription>
          {blocked
            ? blocked
            : `Smlouva na ${lease.property_name} (${lease.tenant_names}) se smaže i s měsíčními položkami a nepůjde obnovit. Nájemníci a nemovitost zůstanou.`}
        </DialogDescription>
      </DialogHeader>
      {error && <Notice tone="danger">{error}</Notice>}
      <DialogFooter>
        <Button variant="secondary" onClick={onBack}>
          Zpět
        </Button>
        {!blocked && (
          <Button variant="danger" disabled={busy} onClick={() => void remove()}>
            Smazat smlouvu
          </Button>
        )}
      </DialogFooter>
    </>
  )
}

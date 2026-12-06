import { useState, type FormEvent } from 'react'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { FormShell } from './forms'
import { Amount, Button, Field, Panel, ToneBadge } from './app-ui'
import { api } from '../lib/api'
import { formatCzk, formatDate, parseCzk, todayIso } from '../lib/format'
import { useSubmit } from '../lib/useSubmit'
import type { Deposit } from '../lib/types'

type Mode = 'edit' | 'receive' | 'return' | null

const kc = (halere: number) => String(halere / 100).replace('.', ',')

/**
 * Jistota of a lease (#42): one per lease, outside the balance. The manager enters it, marks it
 * received (the date matters for interest later, #84) and records its return.
 */
export function LeaseDeposit({
  base,
  deposit,
  startDate,
  onDone,
}: {
  base: string
  deposit: Deposit | undefined
  startDate: string
  onDone: (msg: string) => void
}) {
  const [mode, setMode] = useState<Mode>(null)
  const { busy, error, errors, setErrors, run } = useSubmit((msg) => {
    setMode(null)
    onDone(msg)
  })
  const url = deposit ? `${base}deposits/${deposit.id}/` : `${base}deposits/`
  const today = todayIso()
  const overdue = deposit?.status === 'pending' && deposit.due_date && deposit.due_date < today

  function amountOf(form: FormData, name: string, allowZero = false) {
    const value = parseCzk(String(form.get(name) ?? ''))
    if (value === null || value < 0 || (!allowZero && value === 0)) {
      setErrors({ [name]: 'Zadejte kladnou částku, například 50 000.' })
      return null
    }
    return value
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = amountOf(form, 'amount')
    if (amount === null) return
    run(async () => {
      await api(url, {
        method: deposit ? 'PATCH' : 'POST',
        json: { amount, due_date: form.get('due_date') || null },
      })
      return deposit ? 'Jistota je upravená.' : `Jistota ${formatCzk(amount)} je zadaná.`
    })
  }

  function receive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(async () => {
      await api(url, { method: 'PATCH', json: { received_on: form.get('received_on') } })
      return 'Jistota je zapsaná jako přijatá.'
    })
  }

  function giveBack(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const amount = amountOf(form, 'returned_amount', true)
    if (amount === null) return
    run(async () => {
      await api(url, {
        method: 'PATCH',
        json: {
          returned_on: form.get('returned_on'),
          returned_amount: amount,
          return_note: String(form.get('return_note') ?? '').trim(),
        },
      })
      return `Vrácení jistoty ${formatCzk(amount)} je zapsané.`
    })
  }

  function remove() {
    run(async () => {
      await api(url, { method: 'DELETE' })
      return 'Jistota je smazaná.'
    })
  }

  return (
    <Panel aria-labelledby="deposit-heading">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="deposit-heading" className="font-display text-2xl font-bold">
            Jistota
          </h2>
          <p className="text-sm text-muted-foreground">Jistota se nezapočítává do zůstatku nájmu.</p>
        </div>
        {deposit && (
          <ToneBadge tone={overdue ? 'danger' : deposit.status === 'pending' ? 'info' : 'success'}>
            {deposit.status === 'returned'
              ? 'Vrácena'
              : deposit.status === 'received'
                ? 'Přijata'
                : overdue
                  ? 'Po splatnosti'
                  : 'Čeká na úhradu'}
          </ToneBadge>
        )}
      </div>

      {!deposit && mode === null && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="text-muted-foreground">Smlouva nemá jistotu.</p>
          <Button variant="secondary" onClick={() => setMode('edit')}>
            Zadat jistotu
          </Button>
        </div>
      )}

      {deposit && (
        <dl className="mt-3 grid gap-x-6 gap-y-1 sm:grid-cols-[auto_1fr]">
          <dt className="text-muted-foreground">Výše</dt>
          <dd>
            <Amount value={deposit.amount} className="font-semibold" />
          </dd>
          {deposit.status === 'pending' && deposit.due_date && (
            <>
              <dt className="text-muted-foreground">Splatnost</dt>
              <dd className="tabular">{formatDate(deposit.due_date)}</dd>
            </>
          )}
          {deposit.received_on && (
            <>
              <dt className="text-muted-foreground">Přijata</dt>
              <dd className="tabular">
                {formatDate(deposit.received_on)}
                {deposit.from_bank && ' · z banky'}
              </dd>
            </>
          )}
          {deposit.returned_on && (
            <>
              <dt className="text-muted-foreground">Vrácena</dt>
              <dd className="tabular">
                {formatDate(deposit.returned_on)} · <Amount value={deposit.returned_amount ?? 0} />
                {deposit.return_note && ` · ${deposit.return_note}`}
              </dd>
            </>
          )}
        </dl>
      )}

      {deposit && mode === null && deposit.status !== 'returned' && (
        <div className="mt-4 flex flex-wrap gap-2">
          {deposit.status === 'pending' && (
            <>
              <Button onClick={() => setMode('receive')}>Jistota přijata</Button>
              <Button variant="secondary" onClick={() => setMode('edit')}>
                Upravit
              </Button>
              <Button variant="ghost" className="text-muted-foreground" disabled={busy} onClick={remove}>
                Smazat jistotu
              </Button>
            </>
          )}
          {deposit.status === 'received' && (
            <Button variant="secondary" onClick={() => setMode('return')}>
              Vrátit jistotu
            </Button>
          )}
        </div>
      )}

      {mode === 'edit' && (
        <FormShell
          title={deposit ? 'Upravit jistotu' : 'Zadat jistotu'}
          onSubmit={save}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <Field
            label="Výše jistoty (Kč)"
            name="amount"
            id="deposit-amount"
            inputMode="decimal"
            defaultValue={deposit ? kc(deposit.amount) : ''}
            error={errors.amount}
          />
          <Field
            label="Splatnost"
            name="due_date"
            id="deposit-due"
            type="date"
            defaultValue={deposit?.due_date ?? startDate}
            error={errors.due_date}
          />
        </FormShell>
      )}

      {mode === 'receive' && (
        <FormShell
          title="Jistota přijata"
          submitLabel="Zapsat přijetí"
          onSubmit={receive}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <Field
            label="Datum přijetí"
            name="received_on"
            id="deposit-received"
            type="date"
            defaultValue={today}
            max={today}
            required
            error={errors.received_on}
          />
          <p className="self-end text-sm text-muted-foreground">
            Den, kdy peníze přišly na účet. Platbu z avíza banky zapíšete v Platby a banka.
          </p>
        </FormShell>
      )}

      {mode === 'return' && deposit && (
        <FormShell
          title="Vrátit jistotu"
          submitLabel="Zapsat vrácení"
          onSubmit={giveBack}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <Field
            label="Datum vrácení"
            name="returned_on"
            id="deposit-returned"
            type="date"
            defaultValue={today}
            error={errors.returned_on}
          />
          <Field
            label="Vrácená částka (Kč)"
            name="returned_amount"
            id="deposit-returned-amount"
            inputMode="decimal"
            defaultValue={kc(deposit.amount)}
            error={errors.returned_amount}
          />
          <div className="grid gap-1.5 sm:col-span-2">
            <Label htmlFor="deposit-return-note">Proč se vrací méně (při nižší částce povinné)</Label>
            <Textarea
              id="deposit-return-note"
              name="return_note"
              aria-invalid={Boolean(errors.return_note) || undefined}
              aria-describedby={errors.return_note ? 'deposit-return-note-error' : undefined}
            />
            {errors.return_note && (
              <p id="deposit-return-note-error" className="text-sm text-danger-fg">
                {errors.return_note}
              </p>
            )}
          </div>
        </FormShell>
      )}
    </Panel>
  )
}

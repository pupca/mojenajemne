import type { FormEvent } from 'react'
import { FormShell } from './forms'
import { useSubmit } from '../lib/useSubmit'
import { Field } from './app-ui'
import { api } from '../lib/api'
import { formatMonth, parseCzk, todayIso } from '../lib/format'

export function GenerateForm({ base, onDone, onCancel }: { base: string; onDone: (m: string) => void; onCancel: () => void }) {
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

export function ChargeForm({ base, onDone, onCancel }: { base: string; onDone: (m: string) => void; onCancel: () => void }) {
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

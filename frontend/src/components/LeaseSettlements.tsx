import { useState, type FormEvent } from 'react'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { FormShell } from './forms'
import { Amount, Button, Field, Panel, SelectField, ToneBadge } from './app-ui'
import { api } from '../lib/api'
import { formatCzk, formatDate, parseCzk, todayIso } from '../lib/format'
import type { Settlement, SettlementResult } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'

type Mode = { kind: 'new' } | { kind: 'refunded' | 'delete'; item: Settlement } | null

const RESULTS: [SettlementResult, string][] = [
  ['debt', 'Nedoplatek – nájemník doplácí'],
  ['refund', 'Přeplatek – vracíme nájemníkovi'],
  ['even', 'Vyrovnáno'],
]

/** The 15th of next month, the suggested due date of a nedoplatek. */
function nextMonthIso() {
  const d = new Date()
  return new Date(Date.UTC(d.getFullYear(), d.getMonth() + 1, 15)).toISOString().slice(0, 10)
}

function ResultBadge({ item }: { item: Settlement }) {
  if (item.result === 'debt') return <ToneBadge tone="warning">Nedoplatek</ToneBadge>
  if (item.result === 'even') return <ToneBadge tone="neutral">Vyrovnáno</ToneBadge>
  return item.refunded_on ? (
    <ToneBadge tone="success">Přeplatek vrácen</ToneBadge>
  ) : (
    <ToneBadge tone="info">Přeplatek k vrácení</ToneBadge>
  )
}

/**
 * Vyúčtování of a lease (#130): the settlement file and its result. A nedoplatek is a separate
 * one-off payment (the regular charges stay) and the tenant gets it by e-mail with a QR code; a
 * přeplatek is sent back separately and the manager records when.
 */
export function LeaseSettlements({ base, onDone }: { base: string; onDone: (msg: string) => void }) {
  const url = `${base}settlements/`
  const { data, reload } = useApi<Settlement[]>(url)
  const [mode, setMode] = useState<Mode>(null)
  const [result, setResult] = useState<SettlementResult>('debt')
  const { busy, error, errors, setErrors, run } = useSubmit((msg) => {
    setMode(null)
    void reload()
    onDone(msg)
  })
  const items = data ?? []

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const file = form.get('file')
    if (!(file instanceof File) || !file.name) {
      setErrors({ file: 'Vyberte soubor s vyúčtováním.' })
      return
    }
    let amount = 0
    if (result !== 'even') {
      const parsed = parseCzk(String(form.get('amount') ?? ''))
      if (parsed === null || parsed <= 0) {
        setErrors({ amount: 'Zadejte kladnou částku v Kč, např. 1 200.' })
        return
      }
      amount = parsed
    }
    const body = new FormData()
    body.set('file', file)
    body.set('period', String(form.get('period') ?? '').trim())
    body.set('result', result)
    body.set('amount', String(amount))
    if (result === 'debt') body.set('due_date', String(form.get('due_date') ?? ''))
    body.set('note', String(form.get('note') ?? '').trim())
    run(async () => {
      await api(url, { method: 'POST', body })
      if (result === 'debt') return `Vyúčtování je uložené a nájemník dostal e-mail s nedoplatkem ${formatCzk(amount)}.`
      if (result === 'refund')
        return `Vyúčtování je uložené. Přeplatek ${formatCzk(amount)} pošlete nájemníkovi zvlášť.`
      return 'Vyúčtování je uložené a nájemník dostal e-mail.'
    })
  }

  function refunded(event: FormEvent<HTMLFormElement>, item: Settlement) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(async () => {
      await api(`${url}${item.id}/`, { method: 'PATCH', json: { refunded_on: form.get('refunded_on') } })
      return `Přeplatek z vyúčtování ${item.period} je zapsaný jako vrácený.`
    })
  }

  function remove(event: FormEvent<HTMLFormElement>, item: Settlement) {
    event.preventDefault()
    run(async () => {
      await api(`${url}${item.id}/`, { method: 'DELETE' })
      return `Vyúčtování ${item.period} je smazané.`
    })
  }

  return (
    <Panel aria-labelledby="settlements-heading">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="settlements-heading" className="font-display text-2xl font-bold">
            Vyúčtování
          </h2>
          <p className="text-sm text-muted-foreground">
            Nedoplatek se platí zvlášť, pravidelné platby se nemění. Přeplatek pošlete nájemníkovi zvlášť.
          </p>
        </div>
        {mode === null && (
          <Button
            variant="secondary"
            onClick={() => {
              setResult('debt')
              setMode({ kind: 'new' })
            }}
          >
            Přidat vyúčtování
          </Button>
        )}
      </div>

      {items.length > 0 && (
        <ul className="mt-3 divide-y divide-border" aria-label="Vyúčtování smlouvy">
          {items.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
              <a href={item.document.url} target="_blank" rel="noreferrer" className="font-semibold underline">
                {item.document.title}
              </a>
              <ResultBadge item={item} />
              {item.amount > 0 && <Amount value={item.amount} className="font-semibold" />}
              <span className="text-sm text-muted-foreground">
                {item.charge && `splatnost ${formatDate(item.charge.due_date)}`}
                {item.refunded_on && `vráceno ${formatDate(item.refunded_on)}`}
              </span>
              <span className="ml-auto flex gap-2">
                {item.result === 'refund' && !item.refunded_on && mode === null && (
                  <Button variant="secondary" onClick={() => setMode({ kind: 'refunded', item })}>
                    Přeplatek vrácen
                  </Button>
                )}
                {mode === null && (
                  <Button
                    variant="ghost"
                    className="text-muted-foreground"
                    onClick={() => setMode({ kind: 'delete', item })}
                    aria-label={`Smazat vyúčtování ${item.period}`}
                  >
                    Smazat
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      {data && items.length === 0 && mode === null && (
        <p className="mt-3 text-muted-foreground">Ke smlouvě zatím není žádné vyúčtování.</p>
      )}

      {mode?.kind === 'new' && (
        <FormShell
          title="Přidat vyúčtování"
          submitLabel="Uložit a poslat nájemníkovi"
          onSubmit={create}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <Field
            label="Soubor s vyúčtováním (PDF)"
            name="file"
            id="settlement-file"
            type="file"
            accept=".pdf,.docx,.jpg,.jpeg,.png"
            className="h-auto py-2"
            error={errors.file}
          />
          <Field
            label="Období"
            name="period"
            id="settlement-period"
            placeholder="2026"
            defaultValue={String(Number(todayIso().slice(0, 4)) - 1)}
            error={errors.period}
          />
          <SelectField
            label="Výsledek"
            name="result"
            id="settlement-result"
            value={result}
            onChange={(e) => setResult(e.target.value as SettlementResult)}
            error={errors.result}
          >
            {RESULTS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {result !== 'even' && (
            <Field label="Částka (Kč)" name="amount" id="settlement-amount" inputMode="decimal" error={errors.amount} />
          )}
          {result === 'debt' && (
            <Field
              label="Splatnost nedoplatku"
              name="due_date"
              id="settlement-due"
              type="date"
              defaultValue={nextMonthIso()}
              min={todayIso()}
              error={errors.due_date}
            />
          )}
          <div className="grid gap-1.5 sm:col-span-2">
            <Label htmlFor="settlement-note">Poznámka pro nájemníka (nepovinné)</Label>
            <Textarea id="settlement-note" name="note" rows={2} />
          </div>
          <p className="text-sm text-muted-foreground sm:col-span-2">
            Nájemník dostane e-mail s vyúčtováním v portálu.{' '}
            {result === 'debt'
              ? 'U nedoplatku s platebními údaji a QR kódem.'
              : result === 'refund'
                ? 'U přeplatku s informací, že mu ho pošlete zvlášť.'
                : ''}
          </p>
        </FormShell>
      )}

      {mode?.kind === 'refunded' && (
        <FormShell
          title={`Přeplatek z vyúčtování ${mode.item.period} vrácen`}
          submitLabel="Zapsat vrácení"
          onSubmit={(e) => refunded(e, mode.item)}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <Field
            label="Datum vrácení"
            name="refunded_on"
            id="settlement-refunded"
            type="date"
            defaultValue={todayIso()}
            max={todayIso()}
            error={errors.refunded_on}
          />
        </FormShell>
      )}

      {mode?.kind === 'delete' && (
        <FormShell
          title={`Smazat vyúčtování ${mode.item.period}?`}
          submitLabel="Smazat vyúčtování"
          onSubmit={(e) => remove(e, mode.item)}
          onCancel={() => setMode(null)}
          busy={busy}
          error={error}
        >
          <p className="text-sm sm:col-span-2">
            Smaže se dokument
            {mode.item.charge ? ' i předpis nedoplatku, saldo smlouvy se o něj sníží' : ''}. Nájemníkovi se nic
            neposílá.
          </p>
        </FormShell>
      )}
    </Panel>
  )
}

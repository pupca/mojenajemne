import { useState } from 'react'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Checkbox } from '@/components/ui/checkbox'
import { useSubmit } from '../lib/useSubmit'
import { Amount, Button, Notice, Panel } from './app-ui'
import { api } from '../lib/api'
import { formatDate, formatMonth } from '../lib/format'
import type { StartPreview } from '../lib/types'

export function DraftPanel({ base, onStarted }: { base: string; onStarted: (msg: string) => Promise<void> }) {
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

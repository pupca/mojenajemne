import { useState } from 'react'
import { Shuffle } from 'lucide-react'
import { Label } from '@/components/ui/label'
import { Input } from '@/components/ui/input'
import { Button } from './app-ui'
import { api } from '../lib/api'

/** VS input with "Vygenerovat": a random six-digit VS that no other lease of the organization has (#63).
 * The save checks uniqueness again on the server. */
export function VariableSymbolField({
  orgId,
  id,
  defaultValue = '',
  error,
}: {
  orgId: string
  id: string
  defaultValue?: string
  error?: string
}) {
  const [value, setValue] = useState(defaultValue)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState('')
  const shown = failed || error
  async function generate() {
    setBusy(true)
    setFailed('')
    try {
      const data = await api<{ variable_symbol: string }>(`/api/orgs/${orgId}/leases/variable-symbol/`)
      setValue(data.variable_symbol)
    } catch {
      setFailed('Variabilní symbol se nepodařilo vygenerovat. Zkuste to znovu.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>Variabilní symbol</Label>
      <div className="flex gap-2">
        <Input
          id={id}
          name="variable_symbol"
          inputMode="numeric"
          maxLength={10}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          aria-invalid={Boolean(shown) || undefined}
          aria-describedby={shown ? `${id}-error` : undefined}
          className="h-10 min-w-0 flex-1 bg-card tabular"
        />
        <Button type="button" variant="secondary" onClick={() => void generate()} disabled={busy}>
          <Shuffle aria-hidden="true" />
          Vygenerovat
        </Button>
      </div>
      {shown && (
        <p id={`${id}-error`} className="text-sm text-danger-fg">
          {shown}
        </p>
      )}
    </div>
  )
}

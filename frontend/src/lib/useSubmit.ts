import { useState } from 'react'
import { fieldErrors } from './api'

/** Submit state for a form: busy flag, a summary error and per-field errors. */
export function useSubmit(onDone: (msg: string) => void) {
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

import type { FormEvent, ReactNode } from 'react'
import { Button, Notice } from './app-ui'

export function FormShell({
  title,
  submitLabel = 'Uložit',
  onSubmit,
  onCancel,
  busy,
  error,
  children,
}: {
  title: string
  submitLabel?: string
  onSubmit: (e: FormEvent<HTMLFormElement>) => void
  onCancel: () => void
  busy: boolean
  error: string
  children: ReactNode
}) {
  return (
    <form onSubmit={onSubmit} className="mt-4 space-y-4 rounded-[12px] border border-border bg-card p-4" noValidate>
      <h3 className="font-display text-lg font-bold">{title}</h3>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">{children}</div>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? 'Ukládám…' : submitLabel}
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Zrušit
        </Button>
      </div>
    </form>
  )
}

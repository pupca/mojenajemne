import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { Building2, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Field, Notice, PageHeader, Panel } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { api } from '../lib/api'
import type { Property } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

export function Properties() {
  const { organization } = useSession()
  const base = `/api/orgs/${organization?.id}/properties/`
  const { data: properties, error, reload } = useApi<Property[]>(organization ? base : null)
  const [creating, setCreating] = useState(false)
  const [message, setMessage] = useState('')
  useBreadcrumbs([{ label: 'Nemovitosti' }])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nemovitosti"
        description="Domy a jednotky, které pronajímáte, s obsazeností a historií nájemníků."
        actions={
          <Button className="h-10 px-4 hover:bg-primary-hover" onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            Nová nemovitost
          </Button>
        }
      />
      {message && <Notice tone="success">{message}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}
      {!properties && !error && <Skeleton className="h-28 w-full" />}
      {properties?.length === 0 && (
        <Panel>
          <p>Zatím tu není žádná nemovitost. Založte první a přidejte do ní byty, garáže nebo stání.</p>
        </Panel>
      )}
      <ul className="grid gap-4 md:grid-cols-2">
        {properties?.map((p) => (
          <li key={p.id}>
            <Link
              to={`/nemovitosti/${p.id}`}
              className="flex h-full gap-4 rounded-xl bg-card p-5 shadow-xs ring-1 ring-border transition-shadow hover:ring-primary"
            >
              <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand text-brand-foreground">
                <Building2 aria-hidden="true" className="size-5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-display text-lg font-bold">{p.name}</span>
                <span className="block truncate text-sm text-muted-foreground">{p.address || 'Bez adresy'}</span>
                <span className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm">
                  <span>
                    <strong className="tabular">{p.unit_count}</strong>{' '}
                    {plural(p.unit_count, 'jednotka', 'jednotky', 'jednotek')}
                  </span>
                  <span className="text-success-fg">
                    <strong className="tabular">{p.occupied_count}</strong> obsazeno
                  </span>
                  <span className="text-brand-foreground">
                    <strong className="tabular">{p.vacant_count}</strong> volno
                  </span>
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <NewPropertyDialog
        open={creating}
        url={base}
        onClose={() => setCreating(false)}
        onDone={(text) => {
          setCreating(false)
          setMessage(text)
          void reload()
        }}
      />
    </div>
  )
}

export function plural(n: number, one: string, few: string, many: string) {
  return n === 1 ? one : n >= 2 && n <= 4 ? few : many
}

function NewPropertyDialog({
  open,
  url,
  onClose,
  onDone,
}: {
  open: boolean
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(async () => {
      const p = await api<Property>(url, {
        method: 'POST',
        json: { name: String(form.get('name')).trim(), address: String(form.get('address')).trim() },
      })
      return `Nemovitost ${p.name} je založená.`
    })
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Nová nemovitost</DialogTitle>
            <DialogDescription>Dům nebo areál. Jednotky přidáte v jeho detailu.</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field label="Název" name="name" id="property-name" placeholder="např. Korunní 18" error={errors.name} />
          <Field
            label="Adresa"
            name="address"
            id="property-address"
            autoComplete="street-address"
            error={errors.address}
          />
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Ukládám…' : 'Založit nemovitost'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

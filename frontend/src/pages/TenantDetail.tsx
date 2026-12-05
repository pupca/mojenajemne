import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { FileText, Mail, Pencil, Phone, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { Amount, Field, Notice, PageHeader, Panel } from '../components/app-ui'
import { DebtBadge, LeaseStatusBadge, leasePeriod } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { api } from '../lib/api'
import type { Tenant } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

export function TenantDetail() {
  const { organization } = useSession()
  const { tenantId } = useParams()
  const url = `/api/orgs/${organization?.id}/tenants/${tenantId}/`
  const {
    data: tenant,
    error,
    reload,
  } = useApi<Tenant>(organization ? url : null, 'Nájemník neexistuje nebo k němu nemáte přístup.')
  const [editing, setEditing] = useState(false)
  const [message, setMessage] = useState('')
  useBreadcrumbs([{ label: 'Nájemníci', to: '/najemnici' }, { label: tenant?.name ?? 'Nájemník' }])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!tenant) return <Skeleton className="h-40 w-full" />
  const current = tenant.leases.filter((l) => l.current)
  const other = tenant.leases.filter((l) => !l.current)

  return (
    <div className="space-y-6">
      <PageHeader
        title={tenant.name}
        description={
          <span className="flex flex-wrap gap-x-4 gap-y-1">
            {tenant.email && (
              <a href={`mailto:${tenant.email}`} className="inline-flex items-center gap-1.5 hover:underline">
                <Mail aria-hidden="true" className="size-4" />
                {tenant.email}
              </a>
            )}
            {tenant.phone && (
              <a
                href={`tel:${tenant.phone.replace(/\s/g, '')}`}
                className="inline-flex items-center gap-1.5 hover:underline"
              >
                <Phone aria-hidden="true" className="size-4" />
                {tenant.phone}
              </a>
            )}
            {!tenant.email && !tenant.phone && 'Bez kontaktu'}
          </span>
        }
        actions={
          <Button variant="outline" className="h-10 px-4" onClick={() => setEditing(true)}>
            <Pencil aria-hidden="true" />
            Upravit údaje
          </Button>
        }
      />
      {message && <Notice tone="success">{message}</Notice>}

      <Panel className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-muted-foreground">{tenant.outstanding ? 'Zbývá uhradit celkem' : 'Zůstatek'}</p>
          <p className="font-display text-3xl font-extrabold">
            <Amount value={tenant.outstanding} />
          </p>
        </div>
        <DebtBadge outstanding={tenant.outstanding} overdue={tenant.overdue} />
      </Panel>

      <Panel aria-labelledby="leases-heading" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="leases-heading" className="font-display text-lg font-bold">
            Nájmy
          </h2>
          <Button asChild variant="outline" size="sm">
            <Link to={`/najemnici/novy?najemnik=${tenant.id}`}>
              <Plus aria-hidden="true" />
              Další smlouva
            </Link>
          </Button>
        </div>
        {tenant.leases.length === 0 && <p className="text-muted-foreground">Nájemník zatím nemá žádnou smlouvu.</p>}
        <ul className="divide-y rounded-lg ring-1 ring-border">
          {[...current, ...other].map((lease) => (
            <li key={lease.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div>
                <Link to={`/jednotky/${lease.unit}`} className="font-semibold hover:underline">
                  {lease.unit_label} · {lease.property_name}
                </Link>
                <p className="text-sm text-muted-foreground tabular">
                  {leasePeriod(lease)}
                  {lease.tenants.length > 1 &&
                    ` · spolu s ${lease.tenants
                      .filter((t) => t.id !== tenant.id)
                      .map((t) => t.name)
                      .join(', ')}`}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <LeaseStatusBadge lease={lease} />
                <Button asChild variant="outline" size="sm">
                  <Link to={`/smlouvy/${lease.id}`} aria-label={`Smlouva a platby ${lease.unit_label}`}>
                    <FileText aria-hidden="true" />
                    Smlouva a platby
                  </Link>
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </Panel>

      {tenant.note && (
        <Panel aria-labelledby="note-heading">
          <h2 id="note-heading" className="font-display text-lg font-bold">
            Interní poznámka
          </h2>
          <p className="mt-2 whitespace-pre-line">{tenant.note}</p>
        </Panel>
      )}

      <EditTenantDialog
        open={editing}
        tenant={tenant}
        url={url}
        onClose={() => setEditing(false)}
        onDone={(text) => {
          setEditing(false)
          setMessage(text)
          void reload()
        }}
      />
    </div>
  )
}

function EditTenantDialog({
  open,
  tenant,
  url,
  onClose,
  onDone,
}: {
  open: boolean
  tenant: Tenant
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    run(async () => {
      await api(url, {
        method: 'PATCH',
        json: { name: text('name'), email: text('email'), phone: text('phone'), note: text('note') },
      })
      return 'Údaje nájemníka jsou uložené.'
    })
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Upravit nájemníka</DialogTitle>
            <DialogDescription>Kontaktní údaje a poznámka viditelná jen správcům.</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field label="Jméno a příjmení" name="name" id="edit-name" defaultValue={tenant.name} error={errors.name} />
          <Field
            label="E-mail"
            name="email"
            id="edit-email"
            type="email"
            defaultValue={tenant.email}
            error={errors.email}
          />
          <Field
            label="Telefon"
            name="phone"
            id="edit-phone"
            type="tel"
            defaultValue={tenant.phone}
            error={errors.phone}
          />
          <div className="grid gap-1.5">
            <Label htmlFor="edit-note">Interní poznámka</Label>
            <Textarea id="edit-note" name="note" defaultValue={tenant.note} />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Ukládám…' : 'Uložit'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

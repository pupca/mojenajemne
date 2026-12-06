/*
 * Administrace → nájemníci organizace (#120). The admin API takes the app's tenant serializer, so
 * the app's edit dialog and contract details are reused with an admin URL. Tenants come with a
 * lease from the app; here they are edited, invited to the portal and deleted only without leases.
 */
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ChevronLeft, Pencil, Send, Trash2 } from 'lucide-react'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Button, Notice, PageHeader, Panel } from '../components/app-ui'
import { DebtBadge, LeaseStatusBadge, leasePeriod } from '../components/domain'
import { ApiError, api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Tenant } from '../lib/types'
import { useApi } from '../lib/useApi'
import { ContractDetailsPanel, EditTenantDialog } from './TenantDetail'

type AdminTenant = Tenant & { organization: { id: string; name: string } }

const tenantBase = (orgId: string) => `/api/admin/organizations/${orgId}/tenants/`

function portalText(t: Tenant) {
  if (t.portal_status === 'active') return 'používá portál'
  if (t.portal_status === 'invited')
    return `pozvánka odeslána${t.portal_invited_at ? ` ${formatDate(t.portal_invited_at.slice(0, 10))}` : ''}`
  return 'bez přístupu do portálu'
}

/** The organization's tenants, in its detail. */
export function AdminTenantsSection({ orgId }: { orgId: string }) {
  const { data: tenants, error } = useApi<Tenant[]>(tenantBase(orgId))
  return (
    <section aria-labelledby="tenants-heading" className="space-y-3">
      <h2 id="tenants-heading" className="font-display text-xl font-bold">
        Nájemníci
      </h2>
      {!tenants ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-24" />
        )
      ) : tenants.length === 0 ? (
        <p className="text-muted-foreground">Organizace zatím nemá žádného nájemníka.</p>
      ) : (
        <Table aria-label="Nájemníci organizace" scrollLabel="Tabulka nájemníků organizace">
          <TableHeader>
            <TableRow>
              <TableHead>Nájemník</TableHead>
              <TableHead>Kontakt</TableHead>
              <TableHead>Platby</TableHead>
              <TableHead className="text-right">Smlouvy</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {tenants.map((t) => (
              <TableRow key={t.id}>
                <TableCell className="whitespace-normal">
                  <Link
                    to={`/admin/organizace/${orgId}/najemnici/${t.id}`}
                    className="font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    {t.name}
                  </Link>
                  <span className="block text-sm text-muted-foreground">{portalText(t)}</span>
                </TableCell>
                <TableCell className="whitespace-normal">
                  {t.email || <span className="text-muted-foreground">bez e-mailu</span>}
                  {t.phone && <span className="block text-sm text-muted-foreground">{t.phone}</span>}
                </TableCell>
                <TableCell>
                  <DebtBadge outstanding={t.outstanding} overdue={t.overdue} />
                </TableCell>
                <TableCell className="text-right tabular">{t.leases.length}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  )
}

export function AdminTenantPage() {
  const { orgId, tenantId } = useParams()
  const url = `${tenantBase(orgId!)}${tenantId}/`
  const navigate = useNavigate()
  const { data: tenant, error, reload } = useApi<AdminTenant>(url, 'Nájemník neexistuje.')
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  useEffect(() => {
    if (tenant) document.title = `${tenant.name} · Administrace`
  }, [tenant])

  async function act(run: () => Promise<void>, failure: string) {
    setBusy(true)
    setMessage('')
    setActionError('')
    try {
      await run()
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : failure)
    } finally {
      setBusy(false)
    }
  }

  const invite = () =>
    act(async () => {
      await api(`${url}portal-invite/`, { method: 'POST' })
      setMessage(`Pozvánka do portálu je odeslaná na ${tenant!.email}.`)
      void reload()
    }, 'Pozvánku se nepodařilo odeslat.')

  const remove = () =>
    act(async () => {
      await api(url, { method: 'DELETE' })
      navigate(`/admin/organizace/${orgId}`, { state: { message: `Nájemník ${tenant!.name} je smazaný.` } })
    }, 'Nájemníka se nepodařilo smazat.')

  return (
    <div className="space-y-6">
      <Link
        to={`/admin/organizace/${orgId}`}
        className="inline-flex min-h-10 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        {tenant ? tenant.organization.name : 'Organizace'}
      </Link>
      {!tenant && (error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />)}
      {tenant && (
        <>
          <PageHeader
            title={tenant.name}
            description={[tenant.email || 'bez e-mailu', tenant.phone, portalText(tenant)].filter(Boolean).join(' · ')}
            actions={
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>
                  <Pencil aria-hidden="true" />
                  Upravit údaje
                </Button>
                {tenant.portal_status !== 'active' && (
                  <Button variant="secondary" disabled={busy} onClick={() => void invite()}>
                    <Send aria-hidden="true" />
                    {tenant.portal_status === 'invited' ? 'Poslat pozvánku znovu' : 'Pozvat do portálu'}
                  </Button>
                )}
                <Button variant="danger" onClick={() => setDeleting(true)}>
                  <Trash2 aria-hidden="true" />
                  Smazat nájemníka
                </Button>
              </>
            }
          />
          {message && <Notice tone="success">{message}</Notice>}
          {actionError && <Notice tone="danger">{actionError}</Notice>}

          <Panel aria-labelledby="tenant-leases-heading" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="tenant-leases-heading" className="font-display text-xl font-bold">
                Smlouvy
              </h2>
              <DebtBadge outstanding={tenant.outstanding} overdue={tenant.overdue} />
            </div>
            {tenant.leases.length === 0 ? (
              <p className="text-muted-foreground">Nájemník nemá žádnou smlouvu.</p>
            ) : (
              <ul className="divide-y">
                {tenant.leases.map((lease) => (
                  <li key={lease.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span>
                      <Link
                        to={`/admin/organizace/${orgId}/smlouvy/${lease.id}`}
                        className="font-semibold text-primary underline-offset-4 hover:underline"
                      >
                        {lease.property_name}
                      </Link>
                      <span className="block text-sm text-muted-foreground tabular">{leasePeriod(lease)}</span>
                    </span>
                    <LeaseStatusBadge lease={lease} />
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <ContractDetailsPanel tenant={tenant} />
          {tenant.note && (
            <Panel aria-labelledby="tenant-note-heading">
              <h2 id="tenant-note-heading" className="font-display text-xl font-bold">
                Interní poznámka
              </h2>
              <p className="mt-2 whitespace-pre-line">{tenant.note}</p>
            </Panel>
          )}

          <EditTenantDialog
            key={JSON.stringify(tenant)}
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
          <Dialog open={deleting} onOpenChange={(open) => !open && setDeleting(false)}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Smazat nájemníka {tenant.name}?</DialogTitle>
                <DialogDescription>
                  Smazání nejde vrátit. Nájemníka se smlouvou smazat nejde, smlouvy se nejdřív smažou na své stránce.
                </DialogDescription>
              </DialogHeader>
              {actionError && <Notice tone="danger">{actionError}</Notice>}
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="secondary">Zrušit</Button>
                </DialogClose>
                <Button variant="danger" disabled={busy} onClick={() => void remove()}>
                  Smazat nájemníka
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}
    </div>
  )
}

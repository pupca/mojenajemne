/*
 * Administrace → nemovitosti organizace (#119). The admin API takes the app's property
 * serializer, so the app's dialogs are reused with an admin URL. A property is deleted only
 * without leases (those go first on the admin lease page, #121). Photos stay in the app.
 */
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ChevronLeft, Pencil, Plus, Trash2 } from 'lucide-react'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Button, Notice, PageHeader, Panel } from '../components/app-ui'
import { LeaseStatusBadge, OccupancyBadge, leasePeriod, propertyKindLabel } from '../components/domain'
import { PropertyParameters } from '../components/PropertyListing'
import type { AdminProperty, AdminPropertyRow, Property } from '../lib/types'
import { useApi } from '../lib/useApi'
import { DeletePropertyDialog, PropertyDialog } from './Properties'

const propertyBase = (orgId: string) => `/api/admin/organizations/${orgId}/properties/`

/** The organization's properties, in its detail. */
export function AdminPropertiesSection({ orgId }: { orgId: string }) {
  const { data: properties, error, reload } = useApi<AdminPropertyRow[]>(propertyBase(orgId))
  const [creating, setCreating] = useState(false)
  const [message, setMessage] = useState('')
  return (
    <section aria-labelledby="properties-heading" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="properties-heading" className="font-display text-xl font-bold">
          Nemovitosti
        </h2>
        <Button variant="secondary" onClick={() => setCreating(true)}>
          <Plus aria-hidden="true" />
          Přidat nemovitost
        </Button>
      </div>
      {message && <Notice tone="success">{message}</Notice>}
      {!properties ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-24" />
        )
      ) : properties.length === 0 ? (
        <p className="text-muted-foreground">Organizace zatím nemá žádnou nemovitost.</p>
      ) : (
        <Table aria-label="Nemovitosti organizace" scrollLabel="Tabulka nemovitostí organizace">
          <TableHeader>
            <TableRow>
              <TableHead>Nemovitost</TableHead>
              <TableHead>Typ</TableHead>
              <TableHead>Stav</TableHead>
              <TableHead className="text-right">Smlouvy</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {properties.map((p) => (
              <TableRow key={p.id}>
                <TableCell className="whitespace-normal">
                  <Link
                    to={`/admin/organizace/${orgId}/nemovitosti/${p.id}`}
                    className="font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    {p.name}
                  </Link>
                  {p.address && <span className="block text-sm text-muted-foreground">{p.address}</span>}
                </TableCell>
                <TableCell>{propertyKindLabel(p.kind)}</TableCell>
                <TableCell>
                  <OccupancyBadge occupancy={p.occupancy} />
                </TableCell>
                <TableCell className="text-right tabular">{p.leases}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <PropertyDialog
        open={creating}
        property={null}
        url={propertyBase(orgId)}
        onClose={() => setCreating(false)}
        onDone={(text) => {
          setCreating(false)
          setMessage(text)
          void reload()
        }}
      />
    </section>
  )
}

export function AdminPropertyPage() {
  const { orgId, propertyId } = useParams()
  const base = propertyBase(orgId!)
  const url = `${base}${propertyId}/`
  const navigate = useNavigate()
  const { data: prop, error, reload } = useApi<AdminProperty>(url, 'Nemovitost neexistuje.')
  const [message, setMessage] = useState('')
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  useEffect(() => {
    if (prop) document.title = `${prop.name} · Administrace`
  }, [prop])
  const done = (text: string) => {
    setMessage(text)
    void reload()
  }
  // The app's dialogs take a Property; the photo count is all the admin needs of the photos.
  const asProperty = prop ? ({ ...prop, current_lease: null, upcoming_lease: null } as unknown as Property) : null

  return (
    <div className="space-y-6">
      <Link
        to={`/admin/organizace/${orgId}`}
        className="inline-flex min-h-10 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        {prop ? prop.organization.name : 'Organizace'}
      </Link>
      {!prop && (error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />)}
      {prop && asProperty && (
        <>
          <PageHeader
            title={prop.name}
            description={
              <>
                {[prop.address, propertyKindLabel(prop.kind)].filter(Boolean).join(' · ')} ·{' '}
                <OccupancyBadge occupancy={prop.occupancy} />
              </>
            }
            actions={
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>
                  <Pencil aria-hidden="true" />
                  Upravit nemovitost
                </Button>
                <Button variant="danger" onClick={() => setDeleting(true)}>
                  <Trash2 aria-hidden="true" />
                  Smazat nemovitost
                </Button>
              </>
            }
          />
          {message && <Notice tone="success">{message}</Notice>}
          <PropertyParameters prop={asProperty} url={url} onSaved={done} />

          <Panel aria-labelledby="property-leases-heading" className="space-y-3">
            <h2 id="property-leases-heading" className="font-display text-xl font-bold">
              Smlouvy
            </h2>
            {prop.leases.length === 0 ? (
              <p className="text-muted-foreground">K nemovitosti není žádná smlouva.</p>
            ) : (
              <ul className="divide-y">
                {prop.leases.map((lease) => (
                  <li key={lease.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span>
                      <Link
                        to={`/admin/organizace/${orgId}/smlouvy/${lease.id}`}
                        className="font-semibold text-primary underline-offset-4 hover:underline"
                      >
                        {lease.tenant_names}
                      </Link>
                      <span className="block text-sm text-muted-foreground tabular">{leasePeriod(lease)}</span>
                    </span>
                    <LeaseStatusBadge lease={lease} />
                  </li>
                ))}
              </ul>
            )}
            <p className="text-sm text-muted-foreground">
              Fotky: {prop.photos}. Spravují se v aplikaci organizace. Nemovitost se smlouvou smazat nejde, smlouvy se
              nejdřív smažou na jejich stránce.
            </p>
          </Panel>

          <PropertyDialog
            open={editing}
            property={asProperty}
            url={base}
            onClose={() => setEditing(false)}
            onDone={(text) => {
              setEditing(false)
              done(text)
            }}
          />
          <DeletePropertyDialog
            property={deleting ? asProperty : null}
            url={base}
            onClose={() => setDeleting(false)}
            onDone={(text) => navigate(`/admin/organizace/${orgId}`, { state: { message: text } })}
          />
        </>
      )}
    </div>
  )
}

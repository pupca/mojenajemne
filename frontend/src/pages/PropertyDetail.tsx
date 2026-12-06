import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { FileText, Pencil, Trash2, UserPlus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, PageHeader, Panel } from '../components/app-ui'
import { LeaseStatusBadge, OccupancyBadge, TenantLink, leasePeriod, propertyKindLabel } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { ListingCard, PropertyParameters, PropertyPhotos } from '../components/PropertyListing'
import type { PropertyDetail as PropertyDetailData } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'
import { DeletePropertyDialog, PropertyDialog } from './Properties'

export function PropertyDetail() {
  const { organization } = useSession()
  const navigate = useNavigate()
  const { propertyId } = useParams()
  const base = `/api/orgs/${organization?.id}/properties/`
  const url = organization ? `${base}${propertyId}/` : null
  const [message, setMessage] = useState('')
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const {
    data: prop,
    error,
    reload,
  } = useApi<PropertyDetailData>(url, 'Nemovitost neexistuje nebo k ní nemáte přístup.')
  useBreadcrumbs([{ label: 'Nemovitosti', to: '/nemovitosti' }, { label: prop?.name ?? 'Nemovitost' }])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!prop) return <Skeleton className="h-40 w-full" />
  const current = prop.current_lease
  const changed = (text: string) => {
    setMessage(text)
    void reload()
  }
  const actions = (
    <>
      <Button variant="outline" className="h-10 px-4" onClick={() => setEditing(true)}>
        <Pencil aria-hidden="true" />
        Upravit
      </Button>
      <Button
        variant="outline"
        className="h-10 px-4 text-danger-fg"
        onClick={() => setDeleting(true)}
        aria-label={`Smazat nemovitost ${prop.name}`}
      >
        <Trash2 aria-hidden="true" />
        <span className="sr-only sm:not-sr-only">Smazat</span>
      </Button>
      {prop.occupancy === 'vacant' && (
        <Button asChild className="h-10 px-4 hover:bg-primary-hover">
          <Link to={`/najemnici/novy?nemovitost=${prop.id}`}>
            <UserPlus aria-hidden="true" />
            Nový nájemník
          </Link>
        </Button>
      )}
    </>
  )

  return (
    <div className="space-y-6">
      {message && <Notice tone="success">{message}</Notice>}
      <PageHeader
        title={prop.name}
        description={`${propertyKindLabel(prop.kind)} · ${prop.address || 'Bez adresy'}`}
        actions={actions}
      />
      <PropertyDialog
        open={editing}
        property={prop}
        url={base}
        onClose={() => setEditing(false)}
        onDone={(text) => {
          setEditing(false)
          changed(text)
        }}
      />
      <DeletePropertyDialog
        property={deleting ? prop : null}
        url={base}
        onClose={() => setDeleting(false)}
        onDone={(text) => navigate('/nemovitosti', { state: { message: text } })}
      />

      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Panel aria-labelledby="current-heading" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="current-heading" className="font-display text-lg font-bold">
              Aktuální nájem
            </h2>
            <OccupancyBadge occupancy={prop.occupancy} />
          </div>
          {current ? (
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="text-lg">
                  <TenantLink tenant={current.tenant} names={current.tenant_names} />
                </p>
                <p className="text-muted-foreground">{leasePeriod(current)}</p>
              </div>
              <Button asChild variant="outline" className="h-10 px-4">
                <Link to={`/smlouvy/${current.id}`}>
                  <FileText aria-hidden="true" />
                  Smlouva a platby
                </Link>
              </Button>
            </div>
          ) : (
            <p className="text-muted-foreground">
              {prop.occupancy === 'inactive'
                ? 'Nemovitost je mimo provoz.'
                : 'Nemovitost je volná. Přidejte nového nájemníka, smlouva vznikne s ním.'}
            </p>
          )}
        </Panel>
        <ListingCard prop={prop} url={url!} />
      </div>

      <PropertyParameters prop={prop} url={url!} onSaved={changed} />
      <PropertyPhotos prop={prop} url={url!} onChanged={changed} />

      <Panel aria-labelledby="history-heading" className="space-y-4">
        <h2 id="history-heading" className="font-display text-lg font-bold">
          Historie nájemníků
        </h2>
        {prop.leases.length === 0 ? (
          <p className="text-muted-foreground">Nemovitost zatím nebyla pronajatá.</p>
        ) : (
          <div className="overflow-hidden rounded-lg ring-1 ring-border">
            <Table>
              <TableHeader className="bg-muted/60">
                <TableRow>
                  <TableHead className="pl-3">Nájemník</TableHead>
                  <TableHead className="hidden sm:table-cell">Období</TableHead>
                  <TableHead>Stav</TableHead>
                  <TableHead className="pr-3 text-right">
                    <span className="sr-only">Smlouva</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {prop.leases.map((lease) => (
                  <TableRow key={lease.id}>
                    <TableCell className="py-3 pl-3 whitespace-normal">
                      <TenantLink tenant={lease.tenant} names={lease.tenant_names} />
                      <p className="text-sm text-muted-foreground tabular sm:hidden">{leasePeriod(lease)}</p>
                    </TableCell>
                    <TableCell className="hidden tabular sm:table-cell">{leasePeriod(lease)}</TableCell>
                    <TableCell>
                      <LeaseStatusBadge lease={lease} />
                    </TableCell>
                    <TableCell className="pr-3 text-right">
                      <Link
                        to={`/smlouvy/${lease.id}`}
                        className="text-sm font-medium text-primary hover:underline"
                        aria-label={`Smlouva ${lease.tenant_names}, ${leasePeriod(lease)}`}
                      >
                        Smlouva
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Panel>
    </div>
  )
}

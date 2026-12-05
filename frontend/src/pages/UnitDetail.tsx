import { Link, useParams } from 'react-router'
import { Camera, FileText, UserPlus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, PageHeader, Panel } from '../components/app-ui'
import { LeaseStatusBadge, OccupancyBadge, TenantLinks, leasePeriod, unitKindLabel } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import type { UnitDetail as UnitDetailData } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'

export function UnitDetail() {
  const { organization } = useSession()
  const { unitId } = useParams()
  const { data: unit, error } = useApi<UnitDetailData>(
    organization ? `/api/orgs/${organization.id}/units/${unitId}/` : null,
    'Jednotka neexistuje nebo k ní nemáte přístup.',
  )
  useBreadcrumbs([
    { label: 'Nemovitosti', to: '/nemovitosti' },
    ...(unit ? [{ label: unit.property_name, to: `/nemovitosti/${unit.property}` }] : []),
    { label: unit?.label ?? 'Jednotka' },
  ])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!unit) return <Skeleton className="h-40 w-full" />
  const current = unit.current_lease
  const newTenant = (
    <Button asChild className="h-10 px-4 hover:bg-primary-hover">
      <Link to={`/najemnici/novy?jednotka=${unit.id}`}>
        <UserPlus aria-hidden="true" />
        Nový nájemník
      </Link>
    </Button>
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title={unit.label}
        description={`${unitKindLabel(unit.kind)} · ${unit.address || unit.property_name}`}
        actions={unit.occupancy === 'vacant' ? newTenant : undefined}
      />

      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Panel aria-labelledby="current-heading" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="current-heading" className="font-display text-lg font-bold">
              Aktuální nájem
            </h2>
            <OccupancyBadge occupancy={unit.occupancy} />
          </div>
          {current ? (
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="text-lg">
                  <TenantLinks tenants={current.tenants} />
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
              {unit.occupancy === 'inactive'
                ? 'Jednotka je mimo provoz.'
                : 'Jednotka je volná. Přidejte nového nájemníka, smlouva vznikne s ním.'}
            </p>
          )}
        </Panel>
        <Panel aria-labelledby="listing-heading" className="space-y-2 bg-muted/40 shadow-none">
          <h2 id="listing-heading" className="flex items-center gap-2 font-display text-lg font-bold">
            <Camera aria-hidden="true" className="size-5 text-brand-foreground" />
            Fotky a inzerát
          </h2>
          <p className="text-sm text-muted-foreground">
            Připravujeme: fotky, parametry jednotky a text inzerátu ke zkopírování, například na Facebook.
          </p>
        </Panel>
      </div>

      <Panel aria-labelledby="history-heading" className="space-y-4">
        <h2 id="history-heading" className="font-display text-lg font-bold">
          Historie nájemníků
        </h2>
        {unit.leases.length === 0 ? (
          <p className="text-muted-foreground">Jednotka zatím nebyla pronajatá.</p>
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
                {unit.leases.map((lease) => (
                  <TableRow key={lease.id}>
                    <TableCell className="py-3 pl-3 whitespace-normal">
                      <TenantLinks tenants={lease.tenants} />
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

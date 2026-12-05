import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, PageHeader, Panel, ToneBadge } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Lease } from '../lib/types'
import { useSession } from '../session'

const STATUS = {
  draft: { label: 'Koncept', tone: 'neutral' },
  active: { label: 'Aktivní', tone: 'success' },
  ended: { label: 'Ukončená', tone: 'neutral' },
} as const

function NewLeaseButton() {
  return (
    <Button asChild size="lg" className="h-10 px-4 hover:bg-primary-hover">
      <Link to="/smlouvy/nova">
        <Plus aria-hidden="true" />
        Nová smlouva
      </Link>
    </Button>
  )
}

export function Leases() {
  const { organization } = useSession()
  const navigate = useNavigate()
  const [leases, setLeases] = useState<Lease[] | null>(null)
  const [error, setError] = useState('')
  useBreadcrumbs([{ label: 'Smlouvy' }])

  useEffect(() => {
    if (!organization) return
    api<Lease[]>(`/api/orgs/${organization.id}/leases/`)
      .then(setLeases)
      .catch(() => setError('Smlouvy se nepodařilo načíst.'))
  }, [organization])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nájemní smlouvy"
        description="Smlouvy, nájemníci a měsíční předpisy vaší organizace."
        actions={<NewLeaseButton />}
      />
      {error && <Notice tone="danger">{error}</Notice>}
      {!leases && !error && (
        <div className="space-y-2" aria-label="Načítám smlouvy">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      )}
      {leases?.length === 0 && (
        <Panel className="flex flex-col items-start gap-3">
          <p>Zatím tu není žádná smlouva.</p>
          <Link className="font-medium text-primary underline underline-offset-4" to="/smlouvy/nova">
            Založit první smlouvu
          </Link>
        </Panel>
      )}
      {leases && leases.length > 0 && (
        <div className="overflow-hidden rounded-xl bg-card shadow-xs ring-1 ring-border">
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Jednotka</TableHead>
                <TableHead>Nájemníci</TableHead>
                <TableHead className="hidden md:table-cell">Začátek nájmu</TableHead>
                <TableHead className="pr-4 text-right">Stav</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {leases.map((lease) => (
                <TableRow
                  key={lease.id}
                  className="cursor-pointer"
                  onClick={() => navigate(`/smlouvy/${lease.id}`)}
                >
                  <TableCell className="py-3 pl-4">
                    <Link
                      to={`/smlouvy/${lease.id}`}
                      className="font-semibold hover:underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {lease.unit_label}
                    </Link>
                    {lease.address && <p className="text-sm text-muted-foreground">{lease.address}</p>}
                  </TableCell>
                  <TableCell className="whitespace-normal">{lease.tenant_names}</TableCell>
                  <TableCell className="hidden tabular md:table-cell">{formatDate(lease.start_date)}</TableCell>
                  <TableCell className="pr-4 text-right">
                    <ToneBadge tone={STATUS[lease.status].tone}>{STATUS[lease.status].label}</ToneBadge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}

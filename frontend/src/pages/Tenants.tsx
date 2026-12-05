import { Link, useNavigate } from 'react-router'
import { UserPlus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, PageHeader, Panel } from '../components/app-ui'
import { DebtBadge } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { formatDate, todayIso } from '../lib/format'
import type { Tenant } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'

export function NewTenantButton() {
  return (
    <Button asChild className="h-10 px-4 hover:bg-primary-hover">
      <Link to="/najemnici/novy">
        <UserPlus aria-hidden="true" />
        Nový nájemník
      </Link>
    </Button>
  )
}

/** Where the tenant lives now, will live, or rented last. */
function homeOf(t: Tenant) {
  const where = (l: Tenant['leases'][number]) => `${l.unit_label} · ${l.property_name}`
  const current = t.leases.filter((l) => l.current)
  if (current.length) return { text: current.map(where).join(', '), past: false }
  const today = todayIso()
  const upcoming = t.leases.find((l) => l.status !== 'ended' && l.start_date > today)
  if (upcoming) return { text: `Od ${formatDate(upcoming.start_date)} ${where(upcoming)}`, past: false }
  if (t.leases.length) return { text: `Dříve ${where(t.leases[0])}`, past: true }
  return { text: 'Bez smlouvy', past: true }
}

export function Tenants() {
  const { organization } = useSession()
  const navigate = useNavigate()
  const { data: tenants, error } = useApi<Tenant[]>(organization ? `/api/orgs/${organization.id}/tenants/` : null)
  useBreadcrumbs([{ label: 'Nájemníci' }])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nájemníci"
        description="Lidé, kterým pronajímáte, jejich jednotky a stav plateb."
        actions={<NewTenantButton />}
      />
      {error && <Notice tone="danger">{error}</Notice>}
      {!tenants && !error && <Skeleton className="h-28 w-full" />}
      {tenants?.length === 0 && (
        <Panel>
          <p>Zatím tu není žádný nájemník. Přidejte prvního, smlouva vznikne s ním.</p>
        </Panel>
      )}
      {tenants && tenants.length > 0 && (
        <div className="overflow-hidden rounded-xl bg-card shadow-xs ring-1 ring-border">
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Nájemník</TableHead>
                <TableHead className="hidden md:table-cell">Jednotka</TableHead>
                <TableHead className="pr-4 text-right">Platby</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tenants.map((t) => {
                const home = homeOf(t)
                return (
                  <TableRow key={t.id} className="cursor-pointer" onClick={() => navigate(`/najemnici/${t.id}`)}>
                    <TableCell className="py-3 pl-4 whitespace-normal">
                      <Link
                        to={`/najemnici/${t.id}`}
                        className="font-semibold hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {t.name}
                      </Link>
                      <p className="text-sm text-muted-foreground">{[t.email, t.phone].filter(Boolean).join(' · ')}</p>
                      <p className="text-sm md:hidden">{home.text}</p>
                    </TableCell>
                    <TableCell
                      className={`hidden whitespace-normal md:table-cell ${home.past ? 'text-muted-foreground' : ''}`}
                    >
                      {home.text}
                    </TableCell>
                    <TableCell className="pr-4 text-right">
                      <DebtBadge outstanding={t.outstanding} overdue={t.overdue} />
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}

/* Přehled: the manager's home screen. Numbers for the chosen month, the worklist for today. */
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, ArrowDownLeft, Building2, CalendarClock, ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { OverviewSkeleton } from '../components/skeletons'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, Notice, PageHeader, ToneBadge, TONE } from '../components/app-ui'
import { TenantLink } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { formatCzk, formatDate, formatMonth, plural } from '../lib/format'
import type { Overview as OverviewData, OverviewItem } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'

/** "2026-12" for the month `offset` months from now. */
function monthKey(offset: number) {
  const d = new Date()
  const m = new Date(d.getFullYear(), d.getMonth() + offset, 1)
  return `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}`
}

const monthName = (iso: string) => formatMonth(iso).toLowerCase()

function Kpi({
  title,
  icon: Icon,
  value,
  tone,
  children,
}: {
  title: string
  icon: typeof CalendarClock
  value: ReactNode
  tone?: 'danger'
  children: ReactNode
}) {
  return (
    <Card className="gap-3">
      <CardHeader>
        <CardDescription className="flex items-center gap-2">
          <Icon aria-hidden="true" className="size-4" />
          {title}
        </CardDescription>
        <CardTitle
          className={`font-display text-3xl font-extrabold tabular ${tone === 'danger' ? 'text-danger-fg' : ''}`}
        >
          {value}
        </CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">{children}</CardContent>
    </Card>
  )
}

type Tone = keyof typeof TONE

/** How each kind of item reads in the worklist and where its action leads. */
function describe(item: OverviewItem): { reason: string; status: string; tone: Tone; action: string; to: string } {
  const lease = `/smlouvy/${item.lease}`
  const date = item.date ? formatDate(item.date) : ''
  switch (item.kind) {
    case 'overdue':
      return {
        reason: `Neuhrazeno od splatnosti ${date}`,
        status: `Po splatnosti ${item.days} ${plural(item.days ?? 0, 'den', 'dny', 'dní')}`,
        tone: 'danger',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'no_charges':
      return {
        reason: `Předpis za ${monthName(item.date!)} není vystavený`,
        status: 'Chybí předpis',
        tone: 'warning',
        action: 'Vystavit předpis',
        to: lease,
      }
    case 'deposit':
      return {
        reason: date ? `Jistota splatná ${date}` : 'Jistota',
        status: item.days
          ? `Jistota po splatnosti ${item.days} ${plural(item.days, 'den', 'dny', 'dní')}`
          : 'Čeká na jistotu',
        tone: item.days ? 'danger' : 'info',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'due':
      return {
        reason: `Splatnost ${date}`,
        status: 'Čeká na úhradu',
        tone: 'info',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'ending':
      return {
        reason: `Smlouva končí ${date}`,
        status: 'Končí smlouva',
        tone: 'warning',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'starting':
      return {
        reason: `Nájem začíná ${date}`,
        status: 'Nový nájem',
        tone: 'info',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'amendment':
      return {
        reason: `${item.label || 'Dodatek'} platí od ${date}`,
        status: 'Dodatek',
        tone: 'info',
        action: 'Otevřít smlouvu',
        to: lease,
      }
    case 'sign_me':
      return {
        reason: item.label,
        status: 'Čeká na váš podpis',
        tone: 'warning',
        action: 'Podepsat',
        to: `${lease}?dokument=${item.document}`,
      }
    case 'awaiting_tenant':
      return {
        reason: `${item.label} · odesláno ${date}`,
        status: item.days
          ? `Čeká na nájemníka ${item.days} ${plural(item.days, 'den', 'dny', 'dní')}`
          : 'Čeká na nájemníka',
        tone: 'info',
        action: 'Otevřít dokument',
        to: `${lease}?dokument=${item.document}`,
      }
    case 'unsigned':
      return {
        reason: item.label,
        status: item.declined ? 'Podpis odmítnut' : 'Nepodepsaný',
        tone: item.declined ? 'danger' : 'warning',
        action: item.pdf ? 'Vyžádat podpis' : 'Otevřít dokument',
        to: `${lease}?dokument=${item.document}${item.pdf ? '&podpis=1' : ''}`,
      }
    case 'reminder':
      return {
        reason: `Upomínka na dluh ${formatCzk(item.amount ?? 0)} po splatnosti od ${date}`,
        status: item.label === 'Ke schválení' ? 'Upomínka ke schválení' : `Upomínka: ${item.label.toLowerCase()}`,
        tone: item.label === 'Ke schválení' ? 'warning' : 'danger',
        action: 'Vyřídit upomínku',
        to: '/organizace/upozorneni',
      }
    case 'vacant': {
      const photos = item.photo_count ?? 0
      return {
        reason: photos ? `Volné · ${photos} ${plural(photos, 'fotka', 'fotky', 'fotek')}` : 'Volné · zatím bez fotek',
        status: 'Volné',
        tone: 'brand',
        action: 'Připravit inzerát',
        to: `/nemovitosti/${item.property}`,
      }
    }
  }
}

function MonthSwitcher({
  offset,
  setOffset,
  label,
}: {
  offset: number
  setOffset: (n: number) => void
  label: string
}) {
  return (
    <div className="flex items-center gap-1" role="group" aria-label="Měsíc">
      <Button variant="outline" size="icon" aria-label="Předchozí měsíc" onClick={() => setOffset(offset - 1)}>
        <ChevronLeft aria-hidden="true" />
      </Button>
      <span className="min-w-36 text-center font-medium" aria-live="polite">
        {label}
      </span>
      <Button
        variant="outline"
        size="icon"
        aria-label="Následující měsíc"
        disabled={offset >= 1}
        onClick={() => setOffset(offset + 1)}
      >
        <ChevronRight aria-hidden="true" />
      </Button>
      {offset !== 0 && (
        <Button variant="ghost" size="sm" onClick={() => setOffset(0)}>
          Tento měsíc
        </Button>
      )}
    </div>
  )
}

export function Overview() {
  const { organization } = useSession()
  const [offset, setOffset] = useState(0)
  const month = monthKey(offset)
  const { data, error } = useApi<OverviewData>(
    organization ? `/api/orgs/${organization.id}/overview/?month=${month}` : null,
  )
  useBreadcrumbs([{ label: 'Přehled' }])
  const label = formatMonth(`${month}-01`)
  const share = data && data.expected ? Math.min(100, Math.round((data.received / data.expected) * 100)) : 0

  return (
    <div className="space-y-6">
      <PageHeader
        title="Přehled"
        description={`Platby za ${monthName(`${month}-01`)} a co je potřeba vyřídit.`}
        actions={<MonthSwitcher offset={offset} setOffset={setOffset} label={label} />}
      />
      {error && <Notice tone="danger">{error}</Notice>}
      {!data && !error && <OverviewSkeleton />}
      {data && (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Kpi title="Očekáváno" icon={CalendarClock} value={formatCzk(data.expected)}>
              {/* Only issued charges due this month; nájem is paid ahead, so December expects January. */}
              {data.expected_by_period.length === 0
                ? 'Žádné předpisy splatné v tomto měsíci'
                : data.expected_by_period.map((row) => (
                    <span key={row.period ?? 'other'} className="block">
                      {row.period ? `Za ${monthName(row.period)}` : 'Jednorázové položky'} · {formatCzk(row.amount)}
                    </span>
                  ))}
              {data.missing > 0 && (
                <span className="mt-1 block font-semibold text-warning-fg">
                  {data.missing_leases} {plural(data.missing_leases, 'smlouvě', 'smlouvám', 'smlouvám')} chybí předpis
                  za {formatCzk(data.missing)}, viz K vyřízení
                </span>
              )}
            </Kpi>
            <Kpi title="Přijato" icon={ArrowDownLeft} value={formatCzk(data.received)}>
              <Progress value={share} aria-label={`Přijato ${share} % očekávané částky`} className="mb-2 h-2" />
              {share} % očekávané částky
            </Kpi>
            <Kpi
              title="Po splatnosti"
              icon={AlertTriangle}
              value={formatCzk(data.overdue)}
              tone={data.overdue ? 'danger' : undefined}
            >
              {data.overdue
                ? `${data.overdue_leases} ${plural(data.overdue_leases, 'smlouva', 'smlouvy', 'smluv')} s dluhem, stav k dnešku`
                : 'Nikdo nedluží'}
            </Kpi>
            <Kpi title="Nemovitosti" icon={Building2} value={`${data.occupied} z ${data.properties}`}>
              pronajato · {data.vacant} {plural(data.vacant, 'volná', 'volné', 'volných')}
            </Kpi>
          </div>

          <Card className="gap-0 py-0">
            <CardHeader className="border-b py-4">
              <CardTitle className="font-display text-lg font-bold">
                <h2>K vyřízení</h2>
              </CardTitle>
              <CardDescription>Seřazeno podle naléhavosti, nejdřív dluhy po splatnosti a dokumenty k vašemu podpisu.</CardDescription>
            </CardHeader>
            {data.worklist.length === 0 ? (
              <p className="p-6 text-muted-foreground">Vše je vyřízené. Nic nečeká na vaši akci.</p>
            ) : (
              <Table aria-label="K vyřízení">
                <TableHeader className="bg-muted/60">
                  <TableRow>
                    <TableHead className="pl-6">Nemovitost</TableHead>
                    <TableHead className="hidden md:table-cell">Co se děje</TableHead>
                    <TableHead className="hidden md:table-cell">Stav</TableHead>
                    <TableHead className="pr-6 text-right md:pr-2">Částka</TableHead>
                    <TableHead className="hidden pr-6 text-right md:table-cell">
                      <span className="sr-only">Akce</span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.worklist.map((item, i) => {
                    const d = describe(item)
                    const action = (
                      <Button
                        asChild
                        size="sm"
                        variant={['overdue', 'no_charges', 'sign_me'].includes(item.kind) ? 'default' : 'outline'}
                      >
                        <Link to={d.to} aria-label={`${d.action}: ${item.document ? item.label : item.property_name}`}>
                          {d.action}
                        </Link>
                      </Button>
                    )
                    return (
                      <TableRow key={`${item.kind}-${item.property}-${item.lease}-${i}`}>
                        <TableCell className="py-3 pl-6 whitespace-normal">
                          <Link
                            to={`/nemovitosti/${item.property}`}
                            className="inline-flex min-h-6 items-center font-semibold hover:underline"
                          >
                            {item.property_name}
                          </Link>
                          {item.tenant && (
                            <p className="mt-0.5 text-sm leading-6">
                              <TenantLink tenant={item.tenant} />
                            </p>
                          )}
                          <p className="mt-1 text-sm md:hidden">{d.reason}</p>
                          <ToneBadge tone={d.tone} className="mt-2 md:hidden">
                            {d.status}
                          </ToneBadge>
                          <div className="mt-3 md:hidden">{action}</div>
                        </TableCell>
                        <TableCell className="hidden whitespace-normal md:table-cell">{d.reason}</TableCell>
                        <TableCell className="hidden md:table-cell">
                          <ToneBadge tone={d.tone}>{d.status}</ToneBadge>
                        </TableCell>
                        <TableCell className="pr-6 text-right align-top md:pr-2 md:align-middle">
                          {item.amount !== null ? (
                            <Amount value={item.amount} className="font-semibold" />
                          ) : (
                            <span className="text-muted-foreground">—</span>
                          )}
                        </TableCell>
                        <TableCell className="hidden pr-6 text-right md:table-cell">{action}</TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            )}
          </Card>

          <Card className="gap-0 py-0">
            <CardHeader className="border-b py-4">
              <CardTitle className="font-display text-lg font-bold">
                <h2>Poslední platby</h2>
              </CardTitle>
            </CardHeader>
            {data.recent_payments.length === 0 ? (
              <p className="p-6 text-muted-foreground">Zatím žádné platby.</p>
            ) : (
              <ul className="divide-y">
                {data.recent_payments.map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-4 px-6 py-3">
                    <div className="min-w-0">
                      <Link to={`/smlouvy/${p.lease}`} className="font-medium hover:underline">
                        {p.property_name}
                      </Link>
                      <p className="truncate text-sm text-muted-foreground">
                        {formatDate(p.received_on)} · {p.tenant_names}
                      </p>
                    </div>
                    <Amount value={p.amount} className="font-semibold text-success-fg" />
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </div>
  )
}

import { useState } from 'react'
import { AlertTriangle, ArrowDownLeft, CalendarClock, Landmark } from 'lucide-react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, PageHeader, ToneBadge } from '../../components/app-ui'
import { useBreadcrumbs } from '../../components/Layout'
import { formatCzk } from '../../lib/format'
import { DraftNotice } from './DraftNotice'
import { DEMO_PERIOD, overview, worklist } from './demo'

function Kpi({
  title,
  value,
  icon: Icon,
  children,
  tone,
}: {
  title: string
  value: number
  icon: typeof Landmark
  children: React.ReactNode
  tone?: 'danger'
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
          {formatCzk(value)}
        </CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">{children}</CardContent>
    </Card>
  )
}

const PERIODS = ['Tento měsíc', 'Minulý měsíc', 'Rok 2026']

/** Period filter as a segmented control: plain toggle buttons, no tab panels behind it. */
function PeriodFilter() {
  const [period, setPeriod] = useState(PERIODS[0])
  return (
    <div role="group" aria-label="Období" className="inline-flex h-9 rounded-lg bg-muted p-[3px]">
      {PERIODS.map((p) => (
        <button
          key={p}
          type="button"
          aria-pressed={p === period}
          onClick={() => setPeriod(p)}
          className="rounded-md px-3 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground aria-pressed:bg-card aria-pressed:text-foreground aria-pressed:shadow-sm"
        >
          {p}
        </button>
      ))}
    </div>
  )
}

export function OverviewDraft() {
  useBreadcrumbs([{ label: 'Přehled' }])
  const share = Math.round((overview.received / overview.expected) * 100)
  return (
    <div className="space-y-6">
      <DraftNotice />
      <PageHeader
        title="Přehled"
        description={`Platby a položky k vyřízení za ${DEMO_PERIOD}.`}
        actions={
          <PeriodFilter />
        }
      />

      <div className="grid gap-4 md:grid-cols-3">
        <Kpi title="Očekávané platby" value={overview.expected} icon={CalendarClock}>
          {overview.leases} aktivních smluv
        </Kpi>
        <Kpi title="Přijato" value={overview.received} icon={ArrowDownLeft}>
          <Progress value={share} aria-label={`Uhrazeno ${share} % předpisů`} className="mb-2 h-2" />
          {share} % očekávané částky
        </Kpi>
        <Kpi title="Po splatnosti" value={overview.overdue} icon={AlertTriangle} tone="danger">
          {overview.overdueLeases} smlouvy · {overview.unmatched} nespárované platby
        </Kpi>
      </div>

      <Card className="gap-0 py-0">
        <CardHeader className="border-b py-4">
          <CardTitle className="font-display text-lg font-bold">K vyřízení</CardTitle>
          <CardDescription>Seřazeno podle naléhavosti. Nejdřív dluhy po splatnosti.</CardDescription>
          <CardAction>
            <Button variant="outline" size="sm" asChild>
              <Link to="/navrhy/parovani">
                <Landmark aria-hidden="true" />
                Párovat platby ({overview.unmatched})
              </Link>
            </Button>
          </CardAction>
        </CardHeader>
        <Table>
          <TableHeader className="bg-muted/60">
            <TableRow>
              <TableHead className="pl-6">Smlouva</TableHead>
              <TableHead className="hidden md:table-cell">Co se děje</TableHead>
              <TableHead className="hidden md:table-cell">Stav</TableHead>
              <TableHead className="text-right">Částka</TableHead>
              <TableHead className="hidden pr-6 text-right md:table-cell">
                <span className="sr-only">Akce</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {worklist.map((item) => (
              <TableRow key={item.id}>
                <TableCell className="py-3 pl-6 whitespace-normal">
                  <p className="font-semibold">{item.unit}</p>
                  <p className="text-sm text-muted-foreground">{item.tenant}</p>
                  <p className="mt-1 text-sm md:hidden">{item.reason}</p>
                  <ToneBadge tone={item.tone} className="mt-2 md:hidden">
                    {item.status}
                  </ToneBadge>
                </TableCell>
                <TableCell className="hidden whitespace-normal md:table-cell">{item.reason}</TableCell>
                <TableCell className="hidden md:table-cell">
                  <ToneBadge tone={item.tone}>{item.status}</ToneBadge>
                </TableCell>
                <TableCell className="pr-6 text-right align-top md:pr-2 md:align-middle">
                  <Amount value={item.amount} className="font-semibold" />
                </TableCell>
                <TableCell className="hidden pr-6 text-right md:table-cell">
                  <Button variant={item.tone === 'danger' ? 'default' : 'outline'} size="sm">
                    {item.action}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </div>
  )
}

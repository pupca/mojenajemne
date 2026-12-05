import { QRCodeSVG } from 'qrcode.react'
import { ArrowLeft, CalendarClock, Copy, Download, FileText } from 'lucide-react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Amount, StatusBadge } from '../../components/app-ui'
import { Logo } from '../../components/Layout'
import { formatCzk } from '../../lib/format'
import { DraftNotice } from './DraftNotice'
import { tenant } from './demo'

function CopyRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-2 py-2">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-1 font-semibold tabular">
        {value}
        <Button
          variant="ghost"
          size="icon-sm"
          className="text-primary"
          aria-label={`Zkopírovat ${label.toLowerCase()}`}
        >
          <Copy aria-hidden="true" />
        </Button>
      </dd>
    </div>
  )
}

export function TenantPortalDraft() {
  const total = tenant.monthly.reduce((s, m) => s + m.amount, 0)
  // Demo QR in the Czech SPAYD format; the account is invented.
  const spayd = `SPD*1.0*ACC:CZ6508000000192000145399*AM:${(tenant.outstanding / 100).toFixed(2)}*CC:CZK*X-VS:${tenant.vs}`
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <Button variant="ghost" size="sm" asChild>
            <Link to="/smlouvy">
              <ArrowLeft aria-hidden="true" />
              Zpět do správy
            </Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-2xl space-y-4 p-4 pb-12">
        <DraftNotice />
        <div>
          <p className="text-sm text-muted-foreground">Dobrý den, {tenant.name}</p>
          <h1 className="font-display text-2xl font-bold tracking-tight">
            {tenant.unit}
          </h1>
          <p className="text-muted-foreground">{tenant.address}</p>
        </div>

        <Card className="gap-4">
          <CardHeader>
            <CardDescription>K úhradě do {tenant.due}</CardDescription>
            <CardTitle className="font-display text-4xl font-extrabold tabular">
              {formatCzk(tenant.outstanding)}
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-[auto_1fr] sm:items-center">
            <div className="justify-self-center rounded-lg bg-white p-2 ring-1 ring-border">
              <QRCodeSVG value={spayd} size={136} role="img" aria-label="QR platba" />
            </div>
            <dl className="divide-y">
              <CopyRow label="Účet" value={tenant.account} />
              <CopyRow label="Variabilní symbol" value={tenant.vs} />
              <CopyRow label="Částka" value={formatCzk(tenant.outstanding)} />
            </dl>
          </CardContent>
        </Card>

        <Card className="gap-3">
          <CardHeader>
            <CardTitle className="font-display text-lg font-bold">Měsíční platba</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid grid-cols-[1fr_auto] gap-y-2">
              {tenant.monthly.map((m) => (
                <div key={m.label} className="contents">
                  <dt>{m.label}</dt>
                  <dd className="text-right tabular">
                    <Amount value={m.amount} />
                  </dd>
                </div>
              ))}
              <dt className="border-t pt-2 font-semibold">Celkem</dt>
              <dd className="border-t pt-2 text-right font-semibold tabular">
                <Amount value={total} />
              </dd>
            </dl>
            <div className="mt-4 flex gap-3 rounded-lg bg-info-bg p-3 text-sm text-info-fg">
              <CalendarClock aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <p>
                <strong className="font-semibold">Od {tenant.change.from}</strong> bude měsíční platba{' '}
                <Amount value={tenant.change.total} className="font-semibold" /> (+{formatCzk(tenant.change.diff)})
                podle {tenant.change.label}. Do té doby platíte beze změny.
              </p>
            </div>
          </CardContent>
        </Card>

        <Tabs defaultValue="history">
          <TabsList className="h-9 w-full bg-muted">
            <TabsTrigger value="history">Historie plateb</TabsTrigger>
            <TabsTrigger value="docs">Dokumenty</TabsTrigger>
          </TabsList>
          <TabsContent value="history">
            <Card className="py-0">
              <ul className="divide-y">
                {tenant.history.map((h) => (
                  <li key={h.period} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                    <span>
                      <span className="font-medium capitalize">{h.period}</span>
                      <span className="block text-sm text-muted-foreground tabular">
                        <Amount value={h.paid} /> z <Amount value={h.charged} />
                      </span>
                    </span>
                    <StatusBadge status={h.status} />
                  </li>
                ))}
              </ul>
            </Card>
          </TabsContent>
          <TabsContent value="docs">
            <Card className="py-0">
              <ul className="divide-y">
                {tenant.documents.map((d) => (
                  <li key={d.name} className="flex items-center gap-3 px-4 py-3">
                    <FileText aria-hidden="true" className="size-5 shrink-0 text-brand-foreground" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{d.name}</span>
                      <span className="text-sm text-muted-foreground">
                        {d.date} · PDF {d.size}
                      </span>
                    </span>
                    <Button variant="outline" size="icon" aria-label={`Stáhnout ${d.name}`}>
                      <Download aria-hidden="true" />
                    </Button>
                  </li>
                ))}
              </ul>
            </Card>
          </TabsContent>
        </Tabs>
        <Separator />
        <p className="text-center text-sm text-muted-foreground">
          Pronajímatel: {tenant.landlord} · Dotazy k platbám řešte se správcem.
        </p>
      </main>
    </div>
  )
}

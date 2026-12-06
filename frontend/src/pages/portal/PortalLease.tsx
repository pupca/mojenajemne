/*
 * One lease in the tenant portal (#103): Přehled, Platby and Dokumenty, each with its own URL.
 * The layout loads the lease and what waits for a signature; the pages show their part.
 */
import { createContext, useContext, useEffect, useState } from 'react'
import { Check, ChevronsUpDown, FileText, House, PenLine, Receipt } from 'lucide-react'
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Amount, Button, Notice, Panel, ToneBadge } from '../../components/app-ui'
import { PortalSkeleton } from '../../components/skeletons'
import { cn } from '@/lib/utils'
import { formatCzk, formatDate } from '../../lib/format'
import type {
  PortalDocument,
  PortalDocuments,
  PortalLease as Lease,
  PortalLeaseSummary,
  PortalPage,
  PortalPayment,
} from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { ActionCard, LandlordPanel, PayDialog, SignDialog, type PayTarget } from './parts'
import { PortalDocumentsPage } from './PortalDocuments'
import { PortalPaymentsPage } from './PortalPayments'

type LeaseContext = {
  lease: Lease
  base: string
  /** Every document waiting for the tenant's signature. */
  toSign: PortalDocument[]
  sign: (doc: PortalDocument) => void
  pay: (target: PayTarget) => void
  /** Bumped after a signature, so the pages reload their lists. */
  version: number
}

const Context = createContext<LeaseContext | null>(null)

export function usePortalLease() {
  const value = useContext(Context)
  if (!value) throw new Error('usePortalLease outside PortalLease')
  return value
}

const PAGES = [
  { to: '', label: 'Přehled', icon: House, title: '' },
  { to: 'platby', label: 'Platby', icon: Receipt, title: 'Platby' },
  { to: 'dokumenty', label: 'Dokumenty', icon: FileText, title: 'Dokumenty' },
]

export function PortalLease() {
  const { hash } = useLocation()
  const { leaseId } = useParams()
  // E-mails sent before #102 link the settings as /portal/<id>#upozorneni.
  if (hash === '#upozorneni') return <Navigate to="/portal/nastaveni" replace />
  // A fresh view per lease, so a message or open dialog does not carry over to another lease.
  return <LeaseView key={leaseId} />
}

function LeaseView() {
  const { leaseId } = useParams()
  const base = `/api/portal/leases/${leaseId}/`
  const { data: lease, error, reload: reloadLease } = useApi<Lease>(base)
  const { data: documents, reload: reloadDocuments } = useApi<PortalDocuments>(`${base}documents/?page=1`)
  const [signing, setSigning] = useState<PortalDocument | null>(null)
  const [paying, setPaying] = useState<PayTarget | null>(null)
  const [message, setMessage] = useState('')
  const [version, setVersion] = useState(0)

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!lease) return <PortalSkeleton />

  const toSign = documents?.to_sign ?? []
  // After the tenant signs, a co-tenant may sign next (#80): show the reloaded document.
  const current = signing ? (toSign.find((d) => d.id === signing.id) ?? signing) : null
  async function changed(text: string) {
    setMessage(text)
    setVersion((v) => v + 1)
    await Promise.all([reloadLease(), reloadDocuments()])
  }

  return (
    <Context.Provider value={{ lease, base, toSign, sign: setSigning, pay: setPaying, version }}>
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted-foreground">Dobrý den, {lease.tenant_name}</p>
          <LeaseSwitcher current={lease.id} />
        </div>
        <h1 className="font-display text-2xl font-bold tracking-tight">{lease.property_name}</h1>
        <p className="text-muted-foreground">
          {[lease.address, `pronajímatel ${lease.landlord.name}`].filter(Boolean).join(' · ')}
        </p>
      </div>
      <LeaseNav base={`/portal/${lease.id}`} toSign={toSign.length} />
      {message && <Notice tone="success">{message}</Notice>}
      <Routes>
        <Route index element={<Overview />} />
        <Route path="platby" element={<PortalPaymentsPage />} />
        <Route path="dokumenty" element={<PortalDocumentsPage />} />
        <Route path="*" element={<Navigate to={`/portal/${lease.id}`} replace />} />
      </Routes>
      <SignDialog document={current} base={base} onClose={() => setSigning(null)} onChanged={changed} />
      <PayDialog target={paying} onClose={() => setPaying(null)} />
    </Context.Provider>
  )
}

/** With more than one lease (#46), a menu to move between them; nothing with one. */
function LeaseSwitcher({ current }: { current: string }) {
  const { data: leases } = useApi<PortalLeaseSummary[]>('/api/portal/leases/')
  const navigate = useNavigate()
  if (!leases || leases.length < 2) return null
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="secondary" size="sm" className="min-h-10">
          <ChevronsUpDown aria-hidden="true" />
          Přepnout smlouvu ({leases.length})
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-64">
        <DropdownMenuLabel className="font-normal text-muted-foreground">Vaše smlouvy</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {leases.map((item) => (
          <DropdownMenuItem
            key={item.id}
            className="min-h-11"
            aria-current={item.id === current ? 'true' : undefined}
            onSelect={() => navigate(`/portal/${item.id}`)}
          >
            <span className="grid flex-1 leading-tight">
              <span className="font-medium">{item.property_name}</span>
              <span className="text-xs text-muted-foreground">
                {[item.organization, `od ${formatDate(item.start_date)}`, item.status === 'ended' && item.status_label]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
            </span>
            {item.id === current && <Check aria-hidden="true" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** On a phone at the bottom of the screen, within reach of the thumb; above the content otherwise. */
function LeaseNav({ base, toSign }: { base: string; toSign: number }) {
  return (
    <nav
      aria-label="Části smlouvy"
      className="fixed inset-x-0 bottom-0 z-20 border-t bg-card pb-[env(safe-area-inset-bottom)] sm:static sm:rounded-xl sm:border-0 sm:p-1 sm:ring-1 sm:ring-border"
    >
      <ul className="mx-auto grid max-w-3xl grid-cols-3">
        {PAGES.map((page) => (
          <li key={page.label}>
            <NavLink
              to={page.to ? `${base}/${page.to}` : base}
              end
              className={({ isActive }) =>
                cn(
                  'relative flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs font-medium text-muted-foreground sm:min-h-10 sm:flex-row sm:gap-2 sm:rounded-lg sm:text-sm',
                  isActive && 'text-primary sm:bg-primary sm:text-primary-foreground',
                )
              }
            >
              <page.icon aria-hidden="true" className="size-5 sm:size-4" />
              {page.label}
              {page.to === 'dokumenty' && toSign > 0 && (
                <span className="absolute top-1.5 right-[calc(50%-1.75rem)] rounded-full bg-warning-fg px-1.5 text-[0.7rem] leading-4 text-warning-bg sm:static">
                  {toSign}
                  <span className="sr-only"> k podpisu</span>
                </span>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

/** Přehled: what waits for the tenant first, then the lease, the last payments and, last, whom to ask. */
function Overview() {
  const { lease, base, toSign, sign, pay, version } = usePortalLease()
  const { data: payments } = useApi<PortalPage<PortalPayment>>(`${base}payments/?page=1&v=${version}`)
  useEffect(() => {
    document.title = `${lease.property_name} · Portál nájemníka`
  }, [lease])

  const monthlyTotal = lease.monthly.reduce((sum, m) => sum + m.amount, 0)
  // An issued charge is not a debt until its due date passes: only overdue money is "dlužná".
  const overdue = lease.overdue > 0
  const upcoming = lease.outstanding - lease.overdue
  const payFor =
    lease.qr_for === 'monthly'
      ? { title: 'Zaplatit měsíční platbu', qr: 'QR platba na měsíční platbu' }
      : overdue
        ? { title: 'Zaplatit dlužnou částku', qr: 'QR platba na dlužnou částku' }
        : { title: 'Zaplatit příští platbu', qr: 'QR platba na příští platbu' }
  const rent: PayTarget = {
    title: payFor.title,
    amount: lease.qr_amount ?? (lease.outstanding || monthlyTotal),
    qr: lease.qr_payment,
    qrLabel: payFor.qr,
    account: lease.bank_account,
    variableSymbol: lease.variable_symbol,
  }
  const canPay = Boolean(lease.bank_account) && rent.amount > 0
  const deposit = lease.deposit
  const depositDue = deposit?.status === 'pending'
  const monthlyRule =
    monthlyTotal > 0
      ? `Měsíční platba ${formatCzk(monthlyTotal)} se platí předem, do ${lease.due_day}. dne předchozího měsíce.`
      : ''

  return (
    <>
      {toSign.length > 0 && (
        <ActionCard id="to-sign-heading" title="Čeká na váš podpis">
          <ul className="space-y-2">
            {toSign.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{doc.title}</span>
                <Button onClick={() => sign(doc)}>
                  <PenLine aria-hidden="true" />
                  Přečíst a podepsat
                </Button>
              </li>
            ))}
          </ul>
        </ActionCard>
      )}

      {overdue ? (
        <ActionCard id="pay-heading" title="Po splatnosti" tone="danger">
          <p className="font-display text-4xl font-extrabold tabular">{formatCzk(lease.overdue)}</p>
          <p>
            Zaplaťte prosím co nejdřív.
            {upcoming > 0 &&
              lease.next_due &&
              ` Spolu s příští platbou splatnou ${formatDate(lease.next_due.date)} je to ${formatCzk(lease.outstanding)}.`}
          </p>
          {canPay && <Button onClick={() => pay(rent)}>Zaplatit</Button>}
        </ActionCard>
      ) : lease.outstanding > 0 ? (
        <Panel aria-labelledby="pay-heading" className="space-y-3">
          <h2 id="pay-heading" className="font-display text-lg font-bold">
            Příští platba
          </h2>
          <p className="font-display text-4xl font-extrabold tabular">{formatCzk(lease.outstanding)}</p>
          {lease.next_due && <p className="text-muted-foreground">Splatná do {formatDate(lease.next_due.date)}.</p>}
          {canPay && <Button onClick={() => pay(rent)}>Zaplatit</Button>}
        </Panel>
      ) : (
        <Panel aria-labelledby="pay-heading" className="space-y-3">
          <h2 id="pay-heading" className="font-display text-lg font-bold">
            {lease.credit ? `Máte přeplatek ${formatCzk(lease.credit)}` : 'Vše je zaplaceno'}
          </h2>
          {monthlyRule && <p className="text-muted-foreground">{monthlyRule}</p>}
          {canPay && (
            <Button variant="secondary" onClick={() => pay(rent)}>
              Zaplatit měsíční platbu
            </Button>
          )}
        </Panel>
      )}

      {deposit && depositDue && (
        <ActionCard id="deposit-heading" title="Jistota" tone="info">
          <p className="font-display text-3xl font-extrabold tabular">{formatCzk(deposit.amount)}</p>
          <p>
            {deposit.due_date ? `K úhradě do ${formatDate(deposit.due_date)}.` : 'K úhradě.'} Platí se zvlášť,
            nezapočítává se do nájemného a po skončení nájmu se vrací.
          </p>
          {deposit.qr_payment && lease.bank_account && (
            <Button
              onClick={() =>
                pay({
                  title: 'Zaplatit jistotu',
                  amount: deposit.amount,
                  qr: deposit.qr_payment,
                  qrLabel: 'QR platba na jistotu',
                  account: lease.bank_account,
                  variableSymbol: lease.variable_symbol,
                })
              }
            >
              Zaplatit jistotu
            </Button>
          )}
        </ActionCard>
      )}

      <Panel aria-labelledby="lease-heading" className="space-y-3">
        <h2 id="lease-heading" className="font-display text-lg font-bold">
          Vaše smlouva
        </h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
          <dt className="text-muted-foreground">Nájem</dt>
          <dd>
            od {formatDate(lease.start_date)}{' '}
            {lease.end_date ? `do ${formatDate(lease.end_date)}` : 'na dobu neurčitou'}
          </dd>
          {deposit && !depositDue && (
            <>
              <dt className="text-muted-foreground">Jistota</dt>
              <dd>
                {formatCzk(deposit.amount)} ·{' '}
                {deposit.status === 'received'
                  ? `přijata ${formatDate(deposit.received_on!)}`
                  : `vrácena ${formatDate(deposit.returned_on!)}${
                      deposit.returned_amount !== null ? ` (${formatCzk(deposit.returned_amount)})` : ''
                    }`}
              </dd>
            </>
          )}
        </dl>
        {lease.monthly.length > 0 && (
          <div className="border-t pt-3">
            <h3 className="font-semibold">Měsíční platba</h3>
            <dl className="mt-2 grid grid-cols-[1fr_auto] gap-y-1">
              {lease.monthly.map((m) => (
                <div key={m.label} className="contents">
                  <dt>{m.label}</dt>
                  <dd className="text-right tabular">
                    <Amount value={m.amount} />
                  </dd>
                </div>
              ))}
              <dt className="border-t pt-1 font-semibold">Celkem</dt>
              <dd className="border-t pt-1 text-right font-semibold tabular">
                <Amount value={monthlyTotal} />
              </dd>
            </dl>
          </div>
        )}
      </Panel>

      <Panel aria-labelledby="recent-heading" className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h2 id="recent-heading" className="font-display text-lg font-bold">
            Poslední platby
          </h2>
          <Link
            to={`/portal/${lease.id}/platby`}
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            Všechny platby
          </Link>
        </div>
        {payments?.count === 0 && <p className="text-muted-foreground">Zatím žádné přijaté platby.</p>}
        <ul className="divide-y" aria-label="Poslední platby">
          {payments?.results.slice(0, 3).map((p) => (
            <li key={p.id} className="flex justify-between py-2 tabular">
              <span>{formatDate(p.received_on)}</span>
              <span className="flex items-center gap-2">
                <Amount value={p.amount} />
                <ToneBadge tone="success">Přijato</ToneBadge>
              </span>
            </li>
          ))}
        </ul>
      </Panel>

      <LandlordPanel landlord={lease.landlord} />
    </>
  )
}

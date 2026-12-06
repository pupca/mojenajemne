import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { TenantLink } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { PageSkeleton } from '../components/skeletons'
import { LeaseTerms } from '../components/LeaseTerms'
import { LeaseDocuments } from '../components/LeaseDocuments'
import { Amount, Button, Notice, Panel, StatusBadge } from '../components/app-ui'
import { ApiError, api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Balance, Lease, MonthStatus } from '../lib/types'
import { useSession } from '../session'
import { LeaseHistory } from '../components/LeaseHistory'
import { PaymentForm, PaymentInfo, Payments } from '../components/LeasePayments'
import { ChargeForm, GenerateForm } from '../components/LeaseChargeForms'
import { DraftPanel } from '../components/LeaseDraftPanel'

type Form = 'payment' | 'generate' | 'charge' | null

export function LeaseDetail() {
  const { organization } = useSession()
  const { leaseId } = useParams()
  const base = `/api/orgs/${organization?.id}/leases/${leaseId}/`
  const [lease, setLease] = useState<Lease | null>(null)
  const [balance, setBalance] = useState<Balance | null>(null)
  const [loadError, setLoadError] = useState('')
  const [open, setOpen] = useState<Form>(null)
  const location = useLocation()
  const [message, setMessage] = useState<string>(
    (location.state as { message?: string } | null)?.message ?? '',
  )
  const navigate = useNavigate()
  const tenant = lease?.tenant_detail
  useBreadcrumbs([
    { label: 'Nájemníci', to: '/najemnici' },
    ...(tenant ? [{ label: tenant.name, to: `/najemnici/${tenant.id}` }] : []),
    { label: lease ? `Smlouva ${lease.property_name}` : 'Smlouva' },
  ])

  // A message passed by the previous page is shown once, not again after a reload.
  useEffect(() => {
    if (location.state) navigate(location.pathname, { replace: true, state: null })
  }, [location.state, location.pathname, navigate])

  const reload = useCallback(async () => {
    try {
      const [l, b] = await Promise.all([api<Lease>(base), api<Balance>(`${base}charges/balance/`)])
      setLease(l)
      setBalance(b)
      setLoadError('')
    } catch (error) {
      setLoadError(
        error instanceof ApiError && error.status === 404
          ? 'Smlouva neexistuje nebo k ní nemáte přístup.'
          : 'Smlouvu se nepodařilo načíst.',
      )
    }
  }, [base])

  useEffect(() => {
    if (organization) reload()
  }, [organization, reload])

  const done = async (text: string) => {
    setOpen(null)
    setMessage(text)
    await reload()
  }

  if (loadError)
    return (
      <div className="space-y-4">
        <Notice tone="danger">{loadError}</Notice>
        <Button variant="secondary" onClick={reload}>
          Zkusit znovu
        </Button>
      </div>
    )
  if (!lease || !balance) return <PageSkeleton panels={3} />

  const current = balance.history.find((row) => row.remaining > 0) ?? balance.history[0]
  const status: MonthStatus | null =
    balance.outstanding === 0 ? (balance.history.length ? 'paid' : null) : (current?.status ?? 'due')

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold tracking-tight sm:text-[2rem]">{lease.property_name}</h1>
          <p className="text-muted-foreground">
            <TenantLink tenant={lease.tenant_detail} names={lease.tenant_names} /> ·{' '}
            <Link to={`/nemovitosti/${lease.property}`} className="hover:underline">
              {lease.address || 'Detail nemovitosti'}
            </Link>
          </p>
        </div>
        <Button onClick={() => setOpen(open === 'payment' ? null : 'payment')}>
          Zaznamenat platbu
        </Button>
      </header>

      {message && <Notice tone="success">{message}</Notice>}

      {lease.status === 'draft' && <DraftPanel base={base} onStarted={done} />}

      {open === 'payment' && (
        <PaymentForm orgId={organization!.id} lease={lease} onDone={done} onCancel={() => setOpen(null)} />
      )}

      <Panel className="grid gap-6 sm:grid-cols-[1fr_auto_1fr]">
        <div>
          <p className="text-muted-foreground">{balance.credit ? 'Přeplatek' : 'Zbývá uhradit'}</p>
          <p className="my-2 font-display text-4xl font-extrabold">
            <Amount value={balance.credit || balance.outstanding} />
          </p>
          {status && <StatusBadge status={status} />}
        </div>
        <div className="hidden w-px bg-border sm:block" />
        <dl className="grid grid-cols-[1fr_auto] gap-y-2 self-center [&>dd]:pl-6">
          <dt>Předepsáno celkem</dt>
          <dd className="text-right font-semibold">
            <Amount value={balance.charged} />
          </dd>
          <dt>Uhrazeno celkem</dt>
          <dd className="text-right font-semibold">
            <Amount value={balance.paid} />
          </dd>
          {balance.overdue > 0 && (
            <>
              <dt>Z toho po splatnosti</dt>
              <dd className="text-right font-semibold text-danger-fg">
                <Amount value={balance.overdue} />
              </dd>
            </>
          )}
          <dt className="border-t border-border pt-2">Nejbližší splatnost</dt>
          <dd className="border-t border-border pt-2 text-right font-semibold tabular">
            {balance.next_due ? formatDate(balance.next_due.date) : '—'}
          </dd>
        </dl>
      </Panel>

      {balance.qr_payment && <PaymentInfo lease={lease} balance={balance} />}

      <Panel>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-2xl font-bold">Historie po měsících</h2>
          <div className="flex gap-2">
            {lease.status !== 'draft' && (
              <Button variant="secondary" onClick={() => setOpen(open === 'generate' ? null : 'generate')}>
                Vystavit předpis
              </Button>
            )}
            <Button variant="secondary" onClick={() => setOpen(open === 'charge' ? null : 'charge')}>
              Jiná položka
            </Button>
          </div>
        </div>
        {open === 'generate' && <GenerateForm base={base} onDone={done} onCancel={() => setOpen(null)} />}
        {open === 'charge' && <ChargeForm base={base} onDone={done} onCancel={() => setOpen(null)} />}
        {balance.history.length === 0 ? (
          <p className="mt-4 text-muted-foreground">Zatím nejsou vystavené žádné předpisy.</p>
        ) : (
          <LeaseHistory balance={balance} />
        )}
      </Panel>

      <LeaseTerms orgId={organization!.id} lease={lease} onChanged={done} />

      <Payments orgId={organization!.id} balance={balance} onDone={done} />

      <LeaseDocuments base={base} contact={lease.tenant_detail} coTenants={lease.co_tenants} />

      {balance.deposits.length > 0 && (
        <Panel>
          <h2 className="font-display text-2xl font-bold">Jistota</h2>
          <p className="text-sm text-muted-foreground">Jistota se nezapočítává do zůstatku nájmu.</p>
          <ul className="mt-3 space-y-1">
            {balance.deposits.map((d) => (
              <li key={d.id} className="flex justify-between gap-4">
                <span>
                  {d.status === 'returned'
                    ? `Vrácena ${formatDate(d.returned_on!)}`
                    : d.status === 'received'
                      ? `Přijata ${formatDate(d.received_on!)}`
                      : 'Čeká na úhradu'}
                </span>
                <Amount value={d.amount} className="font-semibold" />
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  )
}

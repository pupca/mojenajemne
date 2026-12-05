/* Domain building blocks shared by the Nemovitosti and Nájemníci screens. */
import { Link } from 'react-router'
import { formatCzk, formatDate } from '../lib/format'
import type { LeaseStatus, LeaseSummary, Occupancy, TenantRef, UnitKind } from '../lib/types'
import { ToneBadge } from './app-ui'

export const UNIT_KINDS: [UnitKind, string][] = [
  ['flat', 'Byt'],
  ['garage', 'Garáž'],
  ['parking', 'Parkovací stání'],
  ['commercial', 'Nebytový prostor'],
  ['other', 'Jiné'],
]
export const unitKindLabel = (kind: UnitKind) => UNIT_KINDS.find(([k]) => k === kind)?.[1] ?? kind

const OCCUPANCY = {
  occupied: { label: 'Obsazená', tone: 'success' },
  vacant: { label: 'Volná', tone: 'brand' },
  inactive: { label: 'Mimo provoz', tone: 'neutral' },
} as const

export function OccupancyBadge({ occupancy }: { occupancy: Occupancy }) {
  return <ToneBadge tone={OCCUPANCY[occupancy].tone}>{OCCUPANCY[occupancy].label}</ToneBadge>
}

const LEASE_STATUS = {
  draft: { label: 'Koncept', tone: 'neutral' },
  active: { label: 'Aktivní', tone: 'success' },
  ended: { label: 'Ukončená', tone: 'neutral' },
} as const

export function LeaseStatusBadge({ lease }: { lease: Pick<LeaseSummary, 'status' | 'start_date'> }) {
  if (lease.status === 'active' && lease.start_date > new Date().toLocaleDateString('sv-SE'))
    return <ToneBadge tone="info">Od {formatDate(lease.start_date)}</ToneBadge>
  const s = LEASE_STATUS[lease.status as LeaseStatus]
  return <ToneBadge tone={s.tone}>{s.label}</ToneBadge>
}

/** "1. 1. 2026 – dosud" or "1. 3. 2024 – 31. 12. 2025". */
export function leasePeriod(lease: Pick<LeaseSummary, 'start_date' | 'end_date'>) {
  return `${formatDate(lease.start_date)} – ${lease.end_date ? formatDate(lease.end_date) : 'dosud'}`
}

export function TenantLinks({ tenants }: { tenants: TenantRef[] }) {
  return (
    <>
      {tenants.map((t, i) => (
        <span key={t.id}>
          {i > 0 && ', '}
          <Link to={`/najemnici/${t.id}`} className="font-medium text-primary hover:underline">
            {t.name}
          </Link>
        </span>
      ))}
    </>
  )
}

/** Payment standing of a tenant: nothing owed, owed but not due, or overdue. */
export function DebtBadge({ outstanding, overdue }: { outstanding: number; overdue: number }) {
  if (overdue > 0) return <ToneBadge tone="danger">Po splatnosti {formatCzk(overdue)}</ToneBadge>
  if (outstanding > 0) return <ToneBadge tone="info">K úhradě {formatCzk(outstanding)}</ToneBadge>
  return <ToneBadge tone="success">Bez dluhu</ToneBadge>
}

import { Link } from 'react-router'
import { Amount, Panel, ToneBadge, type TONE } from './app-ui'
import { formatDate, formatDateTime } from '../lib/format'
import type { Reminder, ReminderStatus } from '../lib/types'
import { useApi } from '../lib/useApi'

const TONES: Record<ReminderStatus, keyof typeof TONE> = {
  proposed: 'warning',
  sending: 'danger',
  failed: 'danger',
  sent: 'success',
  dismissed: 'neutral',
  paid: 'neutral',
}

/** Reminders of one lease (#44), newest first; nothing shows until there is one. */
export function LeaseReminders({ orgId, leaseId }: { orgId: string; leaseId: string }) {
  const { data } = useApi<Reminder[]>(`/api/orgs/${orgId}/notifications/reminders/?lease=${leaseId}`)
  if (!data?.length) return null
  const open = data.some((r) => ['proposed', 'sending', 'failed'].includes(r.status))
  return (
    <Panel aria-labelledby="reminders-heading" className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="reminders-heading" className="font-display text-2xl font-bold">
          Upomínky
        </h2>
        {open && (
          <Link to="/organizace/upozorneni" className="text-sm font-medium underline-offset-4 hover:underline">
            Vyřídit upomínku
          </Link>
        )}
      </div>
      <ul className="divide-y" aria-label="Upomínky">
        {data.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              {r.sent_at ? formatDateTime(r.sent_at) : formatDate(r.proposed_on)} · dluh <Amount value={r.overdue} /> od{' '}
              {formatDate(r.oldest_due)}
            </span>
            <ToneBadge tone={TONES[r.status]}>{r.status_label}</ToneBadge>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

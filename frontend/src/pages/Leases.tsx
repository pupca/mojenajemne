import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Panel } from '../components/ui'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Lease } from '../lib/types'
import { useSession } from '../session'

const STATUS = { draft: 'Koncept', active: 'Aktivní', ended: 'Ukončená' }

export function Leases() {
  const { organization } = useSession()
  const [leases, setLeases] = useState<Lease[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!organization) return
    api<Lease[]>(`/api/orgs/${organization.id}/leases/`)
      .then(setLeases)
      .catch(() => setError('Smlouvy se nepodařilo načíst.'))
  }, [organization])

  return (
    <div className="space-y-6">
      <h1 className="font-display text-3xl font-bold">Nájemní smlouvy</h1>
      {error && <p role="alert">{error}</p>}
      {!leases && !error && <p className="text-muted-foreground">Načítám…</p>}
      {leases?.length === 0 && (
        <Panel>
          <p>Zatím tu není žádná smlouva.</p>
          <a className="text-primary underline" href="/admin/leasing/lease/add/">
            Založit smlouvu ve správě dat
          </a>
        </Panel>
      )}
      <ul className="space-y-3">
        {leases?.map((lease) => (
          <li key={lease.id}>
            <Link
              to={`/smlouvy/${lease.id}`}
              className="block rounded-[12px] border border-border bg-surface p-4 hover:border-primary"
            >
              <span className="font-display text-xl font-bold">{lease.unit_label}</span>
              <span className="block text-muted-foreground">
                {lease.tenant_names} · od {formatDate(lease.start_date)} · {STATUS[lease.status]}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

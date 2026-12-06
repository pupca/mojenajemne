import { useEffect } from 'react'
import { LogOut } from 'lucide-react'
import { Navigate, Route, Routes, useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { Logo } from '../../components/Layout'
import { Notice, Panel } from '../../components/app-ui'
import { PortalSkeleton } from '../../components/skeletons'
import type { PortalLeaseSummary } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { useSession } from '../../session'
import { PortalLease } from './PortalLease'

/** The tenant portal: a separate, simple layout for tenants (contact persons of leases). */
export function PortalApp() {
  const { me, logout } = useSession()
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <div className="flex items-center gap-2">
            <span className="hidden text-sm text-muted-foreground sm:inline">{me?.name}</span>
            <Button variant="ghost" size="sm" className="min-h-10" onClick={() => void logout()}>
              <LogOut aria-hidden="true" />
              Odhlásit
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-3xl space-y-4 p-4 pb-28 sm:pb-12">
        <Routes>
          <Route path="/portal" element={<PortalHome />} />
          <Route path="/portal/:leaseId/*" element={<PortalLease />} />
          <Route path="*" element={<Navigate to="/portal" replace />} />
        </Routes>
      </main>
    </div>
  )
}

function PortalHome() {
  const { data: leases, error } = useApi<PortalLeaseSummary[]>('/api/portal/leases/')
  const navigate = useNavigate()
  useEffect(() => {
    document.title = 'Portál nájemníka · MojeNajemne.cz'
    if (leases?.length === 1) navigate(`/portal/${leases[0].id}`, { replace: true })
  }, [leases, navigate])
  if (error) return <Notice tone="danger">{error}</Notice>
  if (!leases || leases.length === 1) return <PortalSkeleton />
  return (
    <>
      <h1 className="font-display text-2xl font-bold tracking-tight">Vaše nájmy</h1>
      {leases.length === 0 && (
        <Panel>
          <p>Zatím tu nemáte žádnou smlouvu. Pokud jste pozvánku dostali, obraťte se na pronajímatele.</p>
        </Panel>
      )}
      <ul className="space-y-2">
        {leases.map((lease) => (
          <li key={lease.id}>
            <a
              href={`/portal/${lease.id}`}
              onClick={(e) => {
                e.preventDefault()
                navigate(`/portal/${lease.id}`)
              }}
              className="block rounded-xl bg-card p-4 ring-1 ring-border hover:bg-muted"
            >
              <span className="block font-semibold">{lease.property_name}</span>
              <span className="text-sm text-muted-foreground">
                {[lease.address, lease.organization, lease.status_label].filter(Boolean).join(' · ')}
              </span>
            </a>
          </li>
        ))}
      </ul>
    </>
  )
}

import { useEffect } from 'react'
import { ChevronDown, LogOut, Settings } from 'lucide-react'
import { Navigate, Route, Routes, useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Logo } from '../../components/Layout'
import { Notice, Panel } from '../../components/app-ui'
import { PortalSkeleton } from '../../components/skeletons'
import type { PortalLeaseSummary } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { useSession } from '../../session'
import { PortalLease } from './PortalLease'
import { PortalSettings } from './PortalSettings'

/** The tenant portal: a separate, simple layout for tenants (contact persons of leases). */
export function PortalApp() {
  const { me, logout } = useSession()
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-3">
          <Logo />
          <AccountMenu name={me?.name || me?.email || 'Účet'} email={me?.email ?? ''} onLogout={() => void logout()} />
        </div>
      </header>
      <main className="mx-auto max-w-3xl space-y-4 p-4 pb-28 sm:pb-12">
        <Routes>
          <Route path="/portal" element={<PortalHome />} />
          <Route path="/portal/nastaveni" element={<PortalSettings />} />
          <Route path="/portal/:leaseId/*" element={<PortalLease />} />
          <Route path="*" element={<Navigate to="/portal" replace />} />
        </Routes>
      </main>
    </div>
  )
}

/** The name in the header opens Nastavení and Odhlásit (#102). */
function AccountMenu({ name, email, onLogout }: { name: string; email: string; onLogout: () => void }) {
  const navigate = useNavigate()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" className="min-h-10 max-w-[60vw]" aria-label={`Účet: ${name}`}>
          <span className="truncate">{name}</span>
          <ChevronDown aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-56">
        <DropdownMenuLabel className="font-normal text-muted-foreground [overflow-wrap:anywhere]">
          {email}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem className="min-h-11" onSelect={() => navigate('/portal/nastaveni')}>
          <Settings aria-hidden="true" />
          Nastavení
        </DropdownMenuItem>
        <DropdownMenuItem className="min-h-11" onSelect={onLogout}>
          <LogOut aria-hidden="true" />
          Odhlásit
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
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

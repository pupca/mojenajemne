import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { LeaseDetail } from './pages/LeaseDetail'
import { LeaseNew } from './pages/LeaseNew'
import { Leases } from './pages/Leases'
import { Login } from './pages/Login'
import { MatchingDraft } from './pages/drafts/MatchingDraft'
import { OverviewDraft } from './pages/drafts/OverviewDraft'
import { TenantPortalDraft } from './pages/drafts/TenantPortalDraft'
import { useSession } from './session'

export default function App() {
  const { me, loading } = useSession()
  if (loading) return <p className="p-8 text-muted-foreground">Načítám…</p>
  if (!me) return <Login />
  if (!me.organizations.length)
    return <p className="p-8">Nejste členem žádné organizace. Požádejte správce o pozvánku.</p>
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/smlouvy" element={<Leases />} />
        <Route path="/smlouvy/nova" element={<LeaseNew />} />
        <Route path="/smlouvy/:leaseId" element={<LeaseDetail />} />
        {/* Design drafts with demo data, not wired to the API yet. */}
        <Route path="/navrhy/prehled" element={<OverviewDraft />} />
        <Route path="/navrhy/parovani" element={<MatchingDraft />} />
        <Route path="*" element={<Navigate to="/smlouvy" replace />} />
      </Route>
      <Route path="/navrhy/portal" element={<TenantPortalDraft />} />
    </Routes>
  )
}

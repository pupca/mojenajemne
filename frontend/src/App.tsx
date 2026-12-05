import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { LeaseDetail } from './pages/LeaseDetail'
import { Properties } from './pages/Properties'
import { PropertyDetail } from './pages/PropertyDetail'
import { TenantDetail } from './pages/TenantDetail'
import { TenantNew } from './pages/TenantNew'
import { Tenants } from './pages/Tenants'
import { UnitDetail } from './pages/UnitDetail'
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
        <Route path="/nemovitosti" element={<Properties />} />
        <Route path="/nemovitosti/:propertyId" element={<PropertyDetail />} />
        <Route path="/jednotky/:unitId" element={<UnitDetail />} />
        <Route path="/najemnici" element={<Tenants />} />
        <Route path="/najemnici/novy" element={<TenantNew />} />
        <Route path="/najemnici/:tenantId" element={<TenantDetail />} />
        <Route path="/smlouvy/:leaseId" element={<LeaseDetail />} />
        {/* The lease list moved under Nájemníci. */}
        <Route path="/smlouvy" element={<Navigate to="/najemnici" replace />} />
        {/* Design drafts with demo data, not wired to the API yet. */}
        <Route path="/navrhy/prehled" element={<OverviewDraft />} />
        <Route path="/navrhy/parovani" element={<MatchingDraft />} />
        <Route path="*" element={<Navigate to="/nemovitosti" replace />} />
      </Route>
      <Route path="/navrhy/portal" element={<TenantPortalDraft />} />
    </Routes>
  )
}

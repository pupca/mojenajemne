import { Navigate, Route, Routes, useMatch } from 'react-router'
import { Layout } from './components/Layout'
import { LoginSkeleton } from './components/skeletons'
import { LeaseDetail } from './pages/LeaseDetail'
import { Properties } from './pages/Properties'
import { PropertyDetail } from './pages/PropertyDetail'
import { TenantDetail } from './pages/TenantDetail'
import { TenantNew } from './pages/TenantNew'
import { Tenants } from './pages/Tenants'
import { Login } from './pages/Login'
import { Overview } from './pages/Overview'
import { OrganizationMembers } from './pages/OrganizationMembers'
import { OrganizationLandlord } from './pages/OrganizationLandlord'
import { OrganizationNotifications } from './pages/OrganizationNotifications'
import { ForgotPassword, SetPassword } from './pages/SetPassword'
import { PortalApp } from './pages/portal/PortalApp'
import { Bank } from './pages/Bank'
import { AdminApp } from './pages/Admin'
import { useSession } from './session'

/** Přihlásit se jako (#88): always visible while a superadmin acts as someone else. */
function ImpersonationBanner() {
  const { me, logout } = useSession()
  if (!me?.impersonated_by) return null
  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-warning-bg px-4 py-2 text-center text-sm text-warning-fg"
    >
      <span>
        Jste přihlášeni jako <strong>{me.name || me.email}</strong> přes administraci ({me.impersonated_by}).
      </span>
      <button type="button" className="font-semibold underline underline-offset-4" onClick={() => void logout()}>
        Odhlásit se
      </button>
    </div>
  )
}

export default function App() {
  return (
    <>
      <ImpersonationBanner />
      <AppRoutes />
    </>
  )
}

function AppRoutes() {
  const { me, loading } = useSession()
  // Public pages: setting a password from an invitation or reset e-mail.
  const password = useMatch('/heslo/:uid/:token')
  const forgot = useMatch('/zapomenute-heslo')
  const admin = useMatch('/admin/*')
  if (password) return <SetPassword uid={password.params.uid ?? ''} token={password.params.token ?? ''} />
  if (forgot) return <ForgotPassword />
  if (loading) return <LoginSkeleton />
  if (!me) return <Login />
  // Administrace (#96): its own shell, also for a superadmin without organizations.
  if (me.is_superuser && (admin || (!me.organizations.length && !me.portal))) return <AdminApp />
  // Tenants (contact persons of leases) use the portal; managers the app.
  if (!me.organizations.length) {
    if (me.portal) return <PortalApp />
    return <p className="p-8">Nejste členem žádné organizace. Požádejte správce o pozvánku.</p>
  }
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/prehled" element={<Overview />} />
        <Route path="/nemovitosti" element={<Properties />} />
        <Route path="/nemovitosti/:propertyId" element={<PropertyDetail />} />
        <Route path="/najemnici" element={<Tenants />} />
        <Route path="/najemnici/novy" element={<TenantNew />} />
        <Route path="/najemnici/:tenantId" element={<TenantDetail />} />
        <Route path="/smlouvy/:leaseId" element={<LeaseDetail />} />
        <Route path="/organizace/pronajimatel" element={<OrganizationLandlord />} />
        <Route path="/organizace/lide" element={<OrganizationMembers />} />
        <Route path="/organizace/upozorneni" element={<OrganizationNotifications />} />
        {/* The lease list moved under Nájemníci. */}
        <Route path="/smlouvy" element={<Navigate to="/najemnici" replace />} />
        {/* Design drafts with demo data, not wired to the API yet. */}
        <Route path="/navrhy/prehled" element={<Navigate to="/prehled" replace />} />
        <Route path="/platby" element={<Bank />} />
        <Route path="/navrhy/parovani" element={<Navigate to="/platby" replace />} />
        <Route path="*" element={<Navigate to="/prehled" replace />} />
      </Route>
    </Routes>
  )
}

/* Administrace (#96): the platform operator's own shell, the same sidebar pattern as the app. */
import { useEffect } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router'
import {
  ArrowLeftRight,
  Building2,
  Check,
  ChevronsUpDown,
  History,
  Landmark,
  LogOut,
  Gauge,
  Mail,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Separator } from '@/components/ui/separator'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from '@/components/ui/sidebar'
import { Logo, NavMenu, initials, type NavItem } from './Layout'
import { useSession } from '../session'

const ADMIN_NAV: NavItem[] = [
  { to: '/admin/organizace', label: 'Organizace', icon: Building2 },
  { to: '/admin/uzivatele', label: 'Uživatelé', icon: Users },
  { to: '/admin/emaily', label: 'E-maily', icon: Mail },
  { to: '/admin/aviza', label: 'Avíza', icon: Landmark },
  { to: '/admin/system', label: 'Systém', icon: Gauge },
  { to: '/admin/audit', label: 'Audit', icon: History },
]

/** Where you are: Administrace, or back to the app (an organization or the tenant portal). */
function Switcher() {
  const { me, organization, selectOrganization } = useSession()
  const navigate = useNavigate()
  const { setOpenMobile } = useSidebar()
  const go = (to: string) => {
    setOpenMobile(false)
    navigate(to)
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <SidebarMenuButton
          size="lg"
          className="bg-card shadow-xs ring-1 ring-sidebar-border data-[state=open]:bg-sidebar-accent"
          tooltip="Přepnout"
        >
          <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <ShieldCheck aria-hidden="true" className="size-4" />
          </span>
          <span className="grid flex-1 text-left leading-tight">
            <span className="truncate text-xs text-muted-foreground">Provozovatel</span>
            <span className="truncate font-semibold">Administrace</span>
          </span>
          <ChevronsUpDown aria-hidden="true" className="ml-auto" />
        </SidebarMenuButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="min-w-60">
        <DropdownMenuItem aria-current="true" onSelect={() => go('/admin')}>
          <ShieldCheck aria-hidden="true" />
          <span className="flex-1">Administrace</span>
          <Check aria-hidden="true" />
        </DropdownMenuItem>
        {(me?.organizations.length || me?.portal) && <DropdownMenuSeparator />}
        {me?.organizations.length ? (
          <>
            <DropdownMenuLabel className="text-muted-foreground">Zpět do aplikace</DropdownMenuLabel>
            {me.organizations.map((org) => (
              <DropdownMenuItem
                key={org.id}
                onSelect={() => {
                  if (org.id !== organization?.id) selectOrganization(org.id)
                  go('/prehled')
                }}
              >
                <Building2 aria-hidden="true" />
                {org.name}
              </DropdownMenuItem>
            ))}
          </>
        ) : (
          me?.portal && (
            <DropdownMenuItem onSelect={() => go('/portal')}>
              <ArrowLeftRight aria-hidden="true" />
              Zpět do portálu nájemníka
            </DropdownMenuItem>
          )
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function AdminSidebar() {
  const { me, logout } = useSession()
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="px-2 pt-1 pb-2 group-data-[collapsible=icon]:hidden">
          <Logo />
        </div>
        <SidebarMenu>
          <SidebarMenuItem>
            <Switcher />
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <NavMenu items={ADMIN_NAV} />
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton size="lg" tooltip="Účet">
                  <Avatar className="size-8 rounded-md">
                    <AvatarFallback className="rounded-md bg-sidebar-accent text-xs font-semibold text-sidebar-accent-foreground">
                      {initials(me?.name || me?.email || '?')}
                    </AvatarFallback>
                  </Avatar>
                  <span className="grid flex-1 text-left leading-tight">
                    <span className="truncate font-medium">{me?.name}</span>
                    <span className="truncate text-xs text-muted-foreground">{me?.email}</span>
                  </span>
                  <ChevronsUpDown aria-hidden="true" className="ml-auto" />
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent side="top" align="start" className="min-w-56">
                <DropdownMenuLabel className="font-normal text-muted-foreground">{me?.email}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={() => void logout()}>
                  <LogOut aria-hidden="true" />
                  Odhlásit
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}

export function AdminLayout() {
  const { pathname } = useLocation()
  const current = ADMIN_NAV.find((item) => pathname.startsWith(item.to))
  useEffect(() => {
    const previous = document.title
    document.title = `${current ? `${current.label} · ` : ''}Administrace · MojeNajemne.cz`
    return () => {
      document.title = previous
    }
  }, [current])
  return (
    <SidebarProvider>
      <AdminSidebar />
      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-4 backdrop-blur">
          <SidebarTrigger className="-ml-1" aria-label="Zobrazit nebo skrýt navigaci" />
          <Separator orientation="vertical" className="mr-2 data-vertical:h-4 data-vertical:self-center" />
          <span className="text-sm text-muted-foreground">Administrace</span>
        </header>
        <div className="mx-auto w-full max-w-7xl p-4 sm:p-8">
          <Outlet />
        </div>
      </SidebarInset>
    </SidebarProvider>
  )
}

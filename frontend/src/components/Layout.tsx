import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import {
  Building2,
  Home,
  Check,
  ChevronsUpDown,
  Landmark,
  LayoutDashboard,
  LogOut,
  Receipt,
  UserCog,
  Bell,
  Users,
  ShieldCheck,
  Contact,
} from 'lucide-react'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb'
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
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from '@/components/ui/sidebar'
import { useSession } from '../session'

/** The brand mark (#40): a house with a tick, "rent in order". Same drawing as public/favicon.svg. */
export function BrandMark({ className = 'size-8' }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 48 48" className={`shrink-0 ${className}`}>
      <rect width="48" height="48" rx="12" className="fill-brand" />
      <g
        fill="none"
        stroke="currentColor"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="text-brand-foreground"
      >
        <path d="M12 23.5 24 13.5l12 10V35a1.5 1.5 0 0 1-1.5 1.5h-21A1.5 1.5 0 0 1 12 35Z" />
        <path d="m18.6 27.4 3.9 3.9 7.2-7.6" />
      </g>
    </svg>
  )
}

/** MojeNajemne.cz, written together (#40). */
export function Logo({ className = '' }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2 font-display text-lg font-extrabold tracking-tight ${className}`}>
      <BrandMark />
      <span>
        <span className="font-semibold text-muted-foreground">Moje</span>Najemne
        <span className="text-brand-foreground">.cz</span>
      </span>
    </span>
  )
}

/* Pages set the last breadcrumb (e.g. the property name) once their data is loaded. */
type Crumb = { label: string; to?: string }
const CrumbContext = createContext<(crumbs: Crumb[]) => void>(() => {})

export function useBreadcrumbs(crumbs: Crumb[]) {
  const set = useContext(CrumbContext)
  const key = JSON.stringify(crumbs)
  useEffect(() => {
    set(JSON.parse(key) as Crumb[])
  }, [key, set])
}

export type NavItem = { to: string; label: string; icon: typeof Home; draft?: boolean; also?: string[] }

const MAIN_NAV: NavItem[] = [
  { to: '/prehled', label: 'Přehled', icon: LayoutDashboard },
  { to: '/nemovitosti', label: 'Nemovitosti', icon: Building2 },
  { to: '/najemnici', label: 'Nájemníci', icon: Users, also: ['/smlouvy'] },
  { to: '/platby', label: 'Platby a banka', icon: Landmark },
]
const LATER_NAV = [{ label: 'Vyúčtování', icon: Receipt }]

export function NavMenu({ items }: { items: NavItem[] }) {
  const { pathname } = useLocation()
  const { setOpenMobile } = useSidebar()
  return (
    <SidebarMenu>
      {items.map((item) => (
        <SidebarMenuItem key={item.to}>
          <SidebarMenuButton
            asChild
            isActive={[item.to, ...(item.also ?? [])].some((p) => pathname === p || pathname.startsWith(`${p}/`))}
            tooltip={item.label}
          >
            <NavLink to={item.to} onClick={() => setOpenMobile(false)}>
              <item.icon aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          </SidebarMenuButton>
          {item.draft && <SidebarMenuBadge className="text-[0.7rem] text-brand-foreground">návrh</SidebarMenuBadge>}
        </SidebarMenuItem>
      ))}
    </SidebarMenu>
  )
}

export function initials(name: string) {
  return name
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()
}

function AppSidebar() {
  const { me, organization, selectOrganization, logout } = useSession()
  const navigate = useNavigate()
  const { setOpenMobile } = useSidebar()
  const superadmin = me?.is_superuser ?? false
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <div className="px-2 pt-1 pb-2 group-data-[collapsible=icon]:hidden">
          <Logo />
        </div>
        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton size="lg" className="bg-card ring-1 ring-sidebar-border" tooltip="Organizace">
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
                    <Building2 aria-hidden="true" className="size-4" />
                  </span>
                  <span className="grid flex-1 text-left leading-tight">
                    <span className="truncate text-xs text-muted-foreground">Organizace</span>
                    <span className="truncate font-semibold">{organization?.name}</span>
                  </span>
                  <ChevronsUpDown aria-hidden="true" className="ml-auto" />
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="min-w-60">
                <DropdownMenuLabel className="text-muted-foreground">Vaše organizace</DropdownMenuLabel>
                {me?.organizations.map((org) => (
                  <DropdownMenuItem
                    key={org.id}
                    aria-current={org.id === organization?.id ? 'true' : undefined}
                    onSelect={() => {
                      if (org.id === organization?.id) return
                      selectOrganization(org.id)
                      setOpenMobile(false)
                      navigate('/prehled')
                    }}
                  >
                    <Building2 aria-hidden="true" />
                    <span className="flex-1">{org.name}</span>
                    {org.id === organization?.id && <Check aria-hidden="true" />}
                  </DropdownMenuItem>
                ))}
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link to="/organizace/pronajimatel" onClick={() => setOpenMobile(false)}>
                    <Contact aria-hidden="true" />
                    Pronajímatel a kontakty
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/organizace/lide" onClick={() => setOpenMobile(false)}>
                    <UserCog aria-hidden="true" />
                    Lidé v organizaci
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/organizace/upozorneni" onClick={() => setOpenMobile(false)}>
                    <Bell aria-hidden="true" />
                    Upozornění a e-maily
                  </Link>
                </DropdownMenuItem>
                {superadmin && (
                  <>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem asChild>
                      <Link to="/admin" onClick={() => setOpenMobile(false)}>
                        <ShieldCheck aria-hidden="true" />
                        Administrace
                      </Link>
                    </DropdownMenuItem>
                  </>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <NavMenu items={MAIN_NAV} />
            <SidebarMenu>
              {LATER_NAV.map((item) => (
                <SidebarMenuItem key={item.label}>
                  <SidebarMenuButton aria-disabled="true" disabled tooltip={`${item.label} (připravujeme)`}>
                    <item.icon aria-hidden="true" />
                    <span>{item.label}</span>
                  </SidebarMenuButton>
                  <SidebarMenuBadge className="text-[0.7rem]">brzy</SidebarMenuBadge>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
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

function Crumbs({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <Breadcrumb>
      <BreadcrumbList>
        {crumbs.map((crumb, index) => (
          <BreadcrumbItemGroup key={`${crumb.label}-${index}`} last={index === crumbs.length - 1} crumb={crumb} />
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  )
}

function BreadcrumbItemGroup({ crumb, last }: { crumb: Crumb; last: boolean }) {
  return (
    <>
      <BreadcrumbItem className="min-w-0">
        {last || !crumb.to ? (
          <BreadcrumbPage className="truncate">{crumb.label}</BreadcrumbPage>
        ) : (
          <BreadcrumbLink asChild>
            {/* min-h-6: a 24 px touch target even when the sticky header overlaps a form control. */}
            <Link to={crumb.to} className="inline-flex min-h-6 items-center">
              {crumb.label}
            </Link>
          </BreadcrumbLink>
        )}
      </BreadcrumbItem>
      {!last && <BreadcrumbSeparator />}
    </>
  )
}

export function Layout({ children }: { children?: ReactNode }) {
  const [crumbs, setCrumbs] = useState<Crumb[]>([])
  return (
    <CrumbContext.Provider value={setCrumbs}>
      <SidebarProvider>
        <AppSidebar />
        <SidebarInset className="min-w-0">
          <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-4 backdrop-blur">
            <SidebarTrigger className="-ml-1" aria-label="Zobrazit nebo skrýt navigaci" />
            <Separator orientation="vertical" className="mr-2 data-vertical:h-4 data-vertical:self-center" />
            <Crumbs crumbs={crumbs} />
          </header>
          <div className="mx-auto w-full max-w-6xl p-4 sm:p-8">{children ?? <Outlet />}</div>
        </SidebarInset>
      </SidebarProvider>
    </CrumbContext.Provider>
  )
}

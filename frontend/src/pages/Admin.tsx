import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router'
import { KeyRound, LogIn, MoreHorizontal, Search, ShieldCheck, UserCheck, UserX } from 'lucide-react'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Button, Notice, PageHeader, ToneBadge } from '../components/app-ui'
import { AdminLayout } from '../components/AdminLayout'
import { formatDateTime } from '../lib/format'
import type { AdminOrganization, AdminUser, AuditEntry } from '../lib/types'
import { ApiError, api } from '../lib/api'
import { useApi } from '../lib/useApi'
import { AdminBankPage } from './AdminBank'
import { AdminEmailsPage } from './AdminEmails'
import { AdminLeasePage } from './AdminLease'
import { AdminPropertyPage } from './AdminProperty'
import { AdminTenantPage } from './AdminTenant'
import { AdminSystemPage } from './AdminSystem'
import { AdminOrganizationDetailPage, CreateOrganizationButton } from './AdminOrganization'

const ROLE = { owner: 'vlastník', manager: 'správce' } as const

const when = (iso: string | null) => (iso ? formatDateTime(iso) : '—')

function Loading({ error }: { error: string }) {
  return error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-32" />
}

function Organizations() {
  const { data, error } = useApi<AdminOrganization[]>('/api/admin/organizations/')
  if (!data) return <Loading error={error} />
  return (
    <div>
      <Table aria-label="Organizace" scrollLabel="Tabulka organizací">
        <TableHeader>
          <TableRow>
            <TableHead>Organizace</TableHead>
            <TableHead>Vlastníci</TableHead>
            <TableHead className="text-right">Lidé</TableHead>
            <TableHead className="text-right">Nemovitosti</TableHead>
            <TableHead className="text-right">Smlouvy</TableHead>
            <TableHead className="text-right">Nájemníci</TableHead>
            <TableHead>Poslední přihlášení</TableHead>
            <TableHead>Založena</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((o) => (
            <TableRow key={o.id}>
              <TableCell className="font-semibold">
                <Link to={`/admin/organizace/${o.id}`} className="text-primary underline-offset-4 hover:underline">
                  {o.name}
                </Link>
                {o.suspended_at && (
                  <ToneBadge tone="danger" className="ml-2">
                    Pozastavená
                  </ToneBadge>
                )}
              </TableCell>
              <TableCell className="whitespace-normal">{o.owners.join(', ') || '—'}</TableCell>
              <TableCell className="text-right tabular">{o.members}</TableCell>
              <TableCell className="text-right tabular">{o.properties}</TableCell>
              <TableCell className="text-right tabular">{o.leases}</TableCell>
              <TableCell className="text-right tabular">{o.tenants}</TableCell>
              <TableCell className="tabular">{when(o.last_login)}</TableCell>
              <TableCell className="tabular">{when(o.created_at)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function Users() {
  const [query, setQuery] = useState('')
  const [submitted, setSubmitted] = useState('')
  const { data, error, reload } = useApi<{ more: boolean; results: AdminUser[] }>(
    `/api/admin/users/?q=${encodeURIComponent(submitted)}`,
  )
  // Search as you type, a moment after the last key.
  useEffect(() => {
    const timer = setTimeout(() => setSubmitted(query.trim()), 300)
    return () => clearTimeout(timer)
  }, [query])

  function search(event: FormEvent) {
    event.preventDefault()
    setSubmitted(query.trim())
  }

  const [switching, setSwitching] = useState<AdminUser | null>(null)
  const [confirming, setConfirming] = useState<{ user: AdminUser; change: Change } | null>(null)
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')

  async function sendLink(user: AdminUser) {
    setMessage('')
    setActionError('')
    try {
      await api(`/api/admin/users/${user.id}/password-link/`, { method: 'POST' })
      setMessage(`Odkaz pro nastavení hesla odešel na ${user.email}.`)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : 'Odkaz se nepodařilo poslat.')
    }
  }

  return (
    <div className="space-y-4">
      <form role="search" onSubmit={search} className="flex max-w-xl items-end gap-2">
        <div className="grid flex-1 gap-1.5">
          <Label htmlFor="user-search">Hledat podle e-mailu nebo jména</Label>
          <Input
            id="user-search"
            type="search"
            className="h-10 bg-card"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <Button type="submit" variant="secondary">
          <Search aria-hidden="true" />
          Hledat
        </Button>
      </form>
      {message && <Notice tone="success">{message}</Notice>}
      {actionError && <Notice tone="danger">{actionError}</Notice>}
      {!data ? (
        <Loading error={error} />
      ) : data.results.length === 0 ? (
        <p className="text-muted-foreground">Nikoho takového jsme nenašli.</p>
      ) : (
        <div>
          <Table aria-label="Uživatelé" scrollLabel="Tabulka uživatelů">
            <TableHeader>
              <TableRow>
                <TableHead>Uživatel</TableHead>
                <TableHead>Organizace</TableHead>
                <TableHead>Nájemník</TableHead>
                <TableHead>Přihlášení</TableHead>
                <TableHead>Naposledy</TableHead>
                <TableHead>
                  <span className="sr-only">Akce</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.results.map((u) => (
                <TableRow key={u.id}>
                  <TableCell className="whitespace-normal">
                    <span className="block font-semibold">{u.name || u.email}</span>
                    {u.name && <span className="block text-sm text-muted-foreground">{u.email}</span>}
                    <span className="mt-1 flex flex-wrap gap-1">
                      {u.is_superuser && <ToneBadge tone="brand">Superadmin</ToneBadge>}
                      {!u.is_active && <ToneBadge tone="danger">Deaktivovaný</ToneBadge>}
                    </span>
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {u.organizations.map((o) => `${o.name} (${ROLE[o.role]})`).join(', ') || '—'}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {u.leases.map((l) => `${l.property} · ${l.organization}`).join(', ') || '—'}
                  </TableCell>
                  <TableCell>
                    {[u.google && 'Google', u.password && 'heslo'].filter(Boolean).join(', ') || 'zatím ne'}
                  </TableCell>
                  <TableCell className="tabular">{when(u.last_login)}</TableCell>
                  <TableCell className="text-right">
                    {!u.is_me && (
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="icon-sm" aria-label={`Akce pro ${u.name || u.email}`}>
                            <MoreHorizontal aria-hidden="true" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end" className="w-60">
                          {u.is_active && !u.is_superuser && (
                            <DropdownMenuItem onSelect={() => setSwitching(u)}>
                              <LogIn aria-hidden="true" />
                              Přihlásit se jako
                            </DropdownMenuItem>
                          )}
                          {u.is_active && (
                            <DropdownMenuItem onSelect={() => void sendLink(u)}>
                              <KeyRound aria-hidden="true" />
                              Poslat odkaz na heslo
                            </DropdownMenuItem>
                          )}
                          {u.is_active && (
                            <DropdownMenuItem
                              onSelect={() => setConfirming({ user: u, change: u.is_superuser ? 'revoke' : 'grant' })}
                            >
                              <ShieldCheck aria-hidden="true" />
                              {u.is_superuser ? 'Odebrat superadmina' : 'Udělat superadminem'}
                            </DropdownMenuItem>
                          )}
                          {!u.is_active ? (
                            <DropdownMenuItem onSelect={() => setConfirming({ user: u, change: 'activate' })}>
                              <UserCheck aria-hidden="true" />
                              Znovu aktivovat
                            </DropdownMenuItem>
                          ) : (
                            !u.is_superuser && (
                              <DropdownMenuItem
                                variant="destructive"
                                onSelect={() => setConfirming({ user: u, change: 'deactivate' })}
                              >
                                <UserX aria-hidden="true" />
                                Deaktivovat
                              </DropdownMenuItem>
                            )
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.more && <p className="mt-2 text-sm text-muted-foreground">Zobrazeno prvních 50, upřesněte hledání.</p>}
        </div>
      )}
      <SwitchDialog user={switching} onClose={() => setSwitching(null)} />
      <ChangeDialog
        target={confirming}
        onClose={() => setConfirming(null)}
        onDone={(text) => {
          setConfirming(null)
          setActionError('')
          setMessage(text)
          void reload()
        }}
      />
    </div>
  )
}

type Change = 'grant' | 'revoke' | 'deactivate' | 'activate'

const CHANGES: Record<
  Change,
  { title: string; text: string; button: string; path: string; json?: object; done: string; danger?: boolean }
> = {
  grant: {
    title: 'Udělat superadminem',
    text: 'Uvidí Administraci: všechny organizace a uživatele, audit, a může se přihlásit jako kdokoli. Zapíše se do auditu.',
    button: 'Udělat superadminem',
    path: 'superadmin',
    json: { grant: true },
    done: 'je teď superadmin.',
  },
  revoke: {
    title: 'Odebrat superadmina',
    text: 'Přijde o Administraci. Členství v organizacích a nájmy mu zůstanou. Zapíše se do auditu.',
    button: 'Odebrat',
    path: 'superadmin',
    json: { grant: false },
    done: 'už není superadmin.',
  },
  deactivate: {
    title: 'Deaktivovat',
    text: 'Nepřihlásí se heslem ani přes Google a jeho otevřená přihlášení hned přestanou platit. Členství, nájmy a data zůstanou, účet jde znovu aktivovat. Zapíše se do auditu.',
    button: 'Deaktivovat',
    path: 'deactivate',
    done: 'je deaktivovaný.',
    danger: true,
  },
  activate: {
    title: 'Znovu aktivovat',
    text: 'Bude se moct znovu přihlásit jako dřív. Zapíše se do auditu.',
    button: 'Aktivovat',
    path: 'activate',
    done: 'je znovu aktivní.',
  },
}

function ChangeDialog({
  target,
  onClose,
  onDone,
}: {
  target: { user: AdminUser; change: Change } | null
  onClose: () => void
  onDone: (text: string) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const change = target ? CHANGES[target.change] : null
  const who = target ? target.user.name || target.user.email : ''
  async function confirm() {
    if (!target || !change) return
    setBusy(true)
    setError('')
    try {
      await api(`/api/admin/users/${target.user.id}/${change.path}/`, { method: 'POST', json: change.json ?? {} })
      onDone(`${who} ${change.done}`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Změna se nepodařila.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={target !== null}
      onOpenChange={(open) => {
        if (!open) {
          setError('')
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {change?.title}: {who}?
          </DialogTitle>
          <DialogDescription>{change?.text}</DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Zrušit</Button>
          </DialogClose>
          <Button variant={change?.danger ? 'danger' : 'primary'} disabled={busy} onClick={() => void confirm()}>
            {change?.button}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Přihlásit se jako (#88): confirm, switch, and reload the whole app as that user. */
function SwitchDialog({ user, onClose }: { user: AdminUser | null; onClose: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function confirm() {
    if (!user) return
    setBusy(true)
    setError('')
    try {
      await api(`/api/admin/users/${user.id}/impersonate/`, { method: 'POST' })
      window.location.assign(user.organizations.length ? '/prehled' : '/')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Přihlášení se nepodařilo.')
      setBusy(false)
    }
  }
  return (
    <Dialog open={user !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Přihlásit se jako {user?.name || user?.email}?</DialogTitle>
          <DialogDescription>
            Uvidíte aplikaci přesně tak, jak ji vidí tento uživatel
            {user && user.leases.length > 0 && user.organizations.length === 0 ? ' (portál nájemníka)' : ''}. Vaše
            přihlášení do administrace skončí, zpět se dostanete odhlášením a novým přihlášením. Můžete všechno, co
            uživatel, včetně podpisu; úkony se zapíší za něj. Přepnutí se zapíše do auditu.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Zrušit</Button>
          </DialogClose>
          <Button disabled={busy} onClick={() => void confirm()}>
            <LogIn aria-hidden="true" />
            Přihlásit se
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Audit() {
  const { data, error } = useApi<AuditEntry[]>('/api/admin/audit/')
  if (!data) return <Loading error={error} />
  if (!data.length) return <p className="text-muted-foreground">Zatím žádná akce.</p>
  return (
    <div>
      <Table aria-label="Audit" scrollLabel="Tabulka auditu">
        <TableHeader>
          <TableRow>
            <TableHead>Kdy</TableHead>
            <TableHead>Akce</TableHead>
            <TableHead>Kdo</TableHead>
            <TableHead>Koho se týká</TableHead>
            <TableHead>Podrobnosti</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((e) => (
            <TableRow key={e.id}>
              <TableCell className="tabular">{when(e.created_at)}</TableCell>
              <TableCell>{e.action_label}</TableCell>
              <TableCell>{e.actor_email || 'server (příkaz)'}</TableCell>
              <TableCell>{[e.target_email, e.organization_name].filter(Boolean).join(' · ') || '—'}</TableCell>
              <TableCell className="whitespace-normal">
                {e.detail}
                {e.ip && <span className="text-muted-foreground"> · {e.ip}</span>}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function Page({
  title,
  description,
  actions,
  children,
}: {
  title: string
  description: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="space-y-6">
      <PageHeader title={title} description={description} actions={actions} />
      {children}
    </div>
  )
}

/**
 * Administrace (#96): the operator's view across organizations at /admin. Only superadmins get
 * here; the API answers 404 to everyone else. Its own shell, so it works without an organization.
 */
export function AdminApp() {
  return (
    <Routes>
      <Route element={<AdminLayout />}>
        <Route
          path="/admin/organizace"
          element={
            <Page
              title="Organizace"
              description="Všechny organizace na platformě."
              actions={<CreateOrganizationButton />}
            >
              <Organizations />
            </Page>
          }
        />
        <Route path="/admin/organizace/:orgId" element={<AdminOrganizationDetailPage />} />
        <Route path="/admin/organizace/:orgId/smlouvy/:leaseId" element={<AdminLeasePage />} />
        <Route path="/admin/organizace/:orgId/nemovitosti/:propertyId" element={<AdminPropertyPage />} />
        <Route path="/admin/organizace/:orgId/najemnici/:tenantId" element={<AdminTenantPage />} />
        <Route
          path="/admin/uzivatele"
          element={
            <Page title="Uživatelé" description="Správci i nájemníci s účtem, napříč organizacemi.">
              <Users />
            </Page>
          }
        />
        <Route
          path="/admin/emaily"
          element={
            <Page title="E-maily" description="Všechny e-maily, které aplikace odeslala nebo nedokázala odeslat.">
              <AdminEmailsPage />
            </Page>
          }
        />
        <Route
          path="/admin/aviza"
          element={
            <Page title="Avíza" description="Bankovní avíza napříč organizacemi: zda chodí a co se nezpracovalo.">
              <AdminBankPage />
            </Page>
          }
        />
        <Route
          path="/admin/system"
          element={
            <Page title="Systém" description="Nasazená verze a plánované úlohy na pozadí.">
              <AdminSystemPage />
            </Page>
          }
        />
        <Route
          path="/admin/audit"
          element={
            <Page title="Audit" description="Každá akce v administraci se zapisuje sem.">
              <Audit />
            </Page>
          }
        />
        <Route path="*" element={<Navigate to="/admin/organizace" replace />} />
      </Route>
    </Routes>
  )
}

import { useState, type FormEvent } from 'react'
import { MoreHorizontal, Send, ShieldCheck, Trash2, UserPlus, UserRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Field, Notice, PageHeader, SelectField } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { ApiError, api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Member, MemberRole } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

const ROLES: [MemberRole, string, string][] = [
  ['manager', 'Správce', 'Eviduje nemovitosti, nájemníky, smlouvy, platby a dokumenty.'],
  ['owner', 'Vlastník organizace', 'Jako správce, navíc zve lidi do organizace a mění jejich role.'],
]

/** "Lidé v organizaci": who can work in the organization; the owner invites and manages them. */
export function OrganizationMembers() {
  const { organization } = useSession()
  const [inviting, setInviting] = useState(false)
  useBreadcrumbs([{ label: 'Lidé v organizaci' }])
  const owner = organization?.role === 'owner'

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lidé v organizaci"
        description={
          owner
            ? `Kdo spravuje nájmy v organizaci ${organization?.name}. Pozvaný si nastaví heslo z e-mailu nebo se přihlásí přes Google.`
            : `Kdo spravuje nájmy v organizaci ${organization?.name}. Lidi zve a jejich role mění vlastník organizace.`
        }
        actions={owner && <InviteButton onClick={() => setInviting(true)} />}
      />
      {organization && (
        <MembersTable
          base={`/api/orgs/${organization.id}/members/`}
          canManage={owner}
          inviting={inviting}
          onInviteClose={() => setInviting(false)}
        />
      )}
    </div>
  )
}

export function InviteButton({ onClick }: { onClick: () => void }) {
  return (
    <Button className="h-10 px-4 hover:bg-primary-hover" onClick={onClick}>
      <UserPlus aria-hidden="true" />
      Pozvat člověka
    </Button>
  )
}

/**
 * The members of one organization with the owner's actions (role, new invitation, removal).
 * Also used in Administrace (#90) with the admin API as `base`.
 */
export function MembersTable({
  base,
  canManage,
  inviting,
  onInviteClose,
}: {
  base: string
  canManage: boolean
  inviting: boolean
  onInviteClose: () => void
}) {
  const { data: members, error, reload } = useApi<Member[]>(base)
  const [removing, setRemoving] = useState<Member | null>(null)
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const owner = canManage

  const done = (text: string) => {
    onInviteClose()
    setRemoving(null)
    setActionError('')
    setMessage(text)
    void reload()
  }

  async function act(member: Member, request: () => Promise<unknown>, text: string) {
    setMessage('')
    setActionError('')
    try {
      await request()
      done(text)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : `Změna u ${member.name} se nepodařila.`)
    }
  }

  return (
    <>
      {message && <Notice tone="success">{message}</Notice>}
      {(error || actionError) && <Notice tone="danger">{error || actionError}</Notice>}
      {!members && !error && <Skeleton className="h-40 w-full" />}
      {members && (
        <div className="overflow-hidden rounded-xl bg-card shadow-xs ring-1 ring-border">
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Jméno</TableHead>
                <TableHead>Role</TableHead>
                <TableHead className="hidden sm:table-cell">Stav</TableHead>
                {owner && (
                  <TableHead className="pr-4 text-right">
                    <span className="sr-only">Akce</span>
                  </TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {members.map((m) => (
                <TableRow key={m.id}>
                  <TableCell className="py-3 pl-4 whitespace-normal">
                    <div className="flex items-center gap-3">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground">
                        <UserRound aria-hidden="true" className="size-4" />
                      </span>
                      <div className="min-w-0">
                        <p className="font-semibold">
                          {m.name}
                          {m.is_me && <span className="font-normal text-muted-foreground"> (vy)</span>}
                        </p>
                        {m.name !== m.email && <p className="text-sm break-all text-muted-foreground">{m.email}</p>}
                        <p className="text-sm text-muted-foreground sm:hidden">{statusText(m)}</p>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>{m.role_label}</TableCell>
                  <TableCell className="hidden text-muted-foreground sm:table-cell">{statusText(m)}</TableCell>
                  {owner && (
                    <TableCell className="pr-4 text-right">
                      {!m.is_me && (
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon-sm" aria-label={`Akce pro ${m.name}`}>
                              <MoreHorizontal aria-hidden="true" />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            {m.role === 'manager' ? (
                              <DropdownMenuItem
                                onSelect={() =>
                                  void act(
                                    m,
                                    () => api(`${base}${m.id}/`, { method: 'PATCH', json: { role: 'owner' } }),
                                    `${m.name} je teď vlastník organizace.`,
                                  )
                                }
                              >
                                <ShieldCheck aria-hidden="true" />
                                Udělat vlastníkem
                              </DropdownMenuItem>
                            ) : (
                              <DropdownMenuItem
                                onSelect={() =>
                                  void act(
                                    m,
                                    () => api(`${base}${m.id}/`, { method: 'PATCH', json: { role: 'manager' } }),
                                    `${m.name} je teď správce.`,
                                  )
                                }
                              >
                                <ShieldCheck aria-hidden="true" />
                                Změnit na správce
                              </DropdownMenuItem>
                            )}
                            {m.status === 'invited' && (
                              <DropdownMenuItem
                                onSelect={() =>
                                  void act(
                                    m,
                                    () => api(`${base}${m.id}/resend/`, { method: 'POST' }),
                                    `Pozvánka je znovu odeslaná na ${m.email}.`,
                                  )
                                }
                              >
                                <Send aria-hidden="true" />
                                Poslat pozvánku znovu
                              </DropdownMenuItem>
                            )}
                            <DropdownMenuItem variant="destructive" onSelect={() => setRemoving(m)}>
                              <Trash2 aria-hidden="true" />
                              Odebrat z organizace
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <InviteDialog open={inviting} url={base} onClose={onInviteClose} onDone={done} />
      <RemoveDialog member={removing} url={base} onClose={() => setRemoving(null)} onDone={done} />
    </>
  )
}

function statusText(m: Member) {
  if (m.status === 'active') return 'Aktivní'
  return m.invited_at ? `Pozvánka odeslána ${formatDate(m.invited_at.slice(0, 10))}` : 'Zatím se nepřihlásil(a)'
}

function InviteDialog({
  open,
  url,
  onClose,
  onDone,
}: {
  open: boolean
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  const [role, setRole] = useState<MemberRole>('manager')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = {
      name: String(form.get('name')).trim(),
      email: String(form.get('email')).trim(),
      role,
    }
    run(async () => {
      const m = await api<Member>(url, { method: 'POST', json: payload })
      return `Pozvánka je odeslaná na ${m.email}.`
    })
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form key={String(open)} onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Pozvat člověka</DialogTitle>
            <DialogDescription>
              Přijde mu e-mail s odkazem na nastavení hesla. Přihlásit se může i přes Google se stejným e-mailem.
            </DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field label="Jméno a příjmení" name="name" id="member-name" autoComplete="off" error={errors.name} />
          <Field
            label="E-mail"
            name="email"
            id="member-email"
            type="email"
            autoComplete="off"
            required
            error={errors.email}
          />
          <SelectField
            label="Role"
            name="role"
            id="member-role"
            value={role}
            onChange={(e) => setRole(e.target.value as MemberRole)}
            aria-describedby="member-role-hint"
            error={errors.role}
          >
            {ROLES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          <p id="member-role-hint" className="-mt-2 text-sm text-muted-foreground">
            {ROLES.find(([value]) => value === role)?.[2]}
          </p>
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Odesílám…' : 'Poslat pozvánku'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function RemoveDialog({
  member,
  url,
  onClose,
  onDone,
}: {
  member: Member | null
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove() {
    if (!member) return
    setBusy(true)
    setError('')
    try {
      await api(`${url}${member.id}/`, { method: 'DELETE' })
      onDone(`${member.name} už v organizaci není.`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Odebrání se nepodařilo.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={member !== null}
      onOpenChange={(o) => {
        if (!o) {
          setError('')
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Odebrat {member?.name} z organizace?</DialogTitle>
          <DialogDescription>
            Ztratí přístup k nemovitostem, smlouvám a platbám této organizace. Jeho účet zůstane, pozvat ho můžete
            znovu.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline" className="h-10 px-4">
              Ponechat
            </Button>
          </DialogClose>
          <Button
            className="h-10 bg-destructive px-4 text-white hover:bg-destructive/90"
            disabled={busy}
            onClick={() => void remove()}
          >
            Odebrat
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

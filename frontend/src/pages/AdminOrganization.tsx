/*
 * Administrace → organization (#90): founding an organization with its first owner, and the
 * detail where a superadmin renames it, manages its members and its notification settings.
 * Every change goes to the audit on the server.
 */
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Building2, ChevronLeft } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Button, Field, Notice, PageHeader, Panel } from '../components/app-ui'
import { ApiError, api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { AdminOrganizationDetail, OrganizationNotifySettings } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { InviteButton, MembersTable } from './OrganizationMembers'
import { Switch, TENANT_SWITCHES } from './OrganizationNotifications'

export function CreateOrganizationButton() {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const { busy, error, errors, run } = useSubmit((id) => navigate(`/admin/organizace/${id}`))

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(async () => {
      const org = await api<AdminOrganizationDetail>('/api/admin/organizations/', {
        method: 'POST',
        json: {
          name: String(form.get('name')).trim(),
          owner_email: String(form.get('owner_email')).trim(),
          owner_name: String(form.get('owner_name')).trim(),
        },
      })
      return org.id
    })
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}>
        <Building2 aria-hidden="true" />
        Založit organizaci
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <form key={String(open)} onSubmit={submit} noValidate className="grid gap-4">
            <DialogHeader>
              <DialogTitle>Založit organizaci</DialogTitle>
              <DialogDescription>
                Vlastníkovi přijde pozvánka s odkazem na nastavení hesla. Přihlásit se může i přes Google se stejným
                e-mailem.
              </DialogDescription>
            </DialogHeader>
            {error && <Notice tone="danger">{error}</Notice>}
            <Field label="Název organizace" name="name" id="org-name" required autoComplete="off" error={errors.name} />
            <Field
              label="E-mail vlastníka"
              name="owner_email"
              id="org-owner-email"
              type="email"
              required
              autoComplete="off"
              error={errors.owner_email}
            />
            <Field
              label="Jméno a příjmení vlastníka"
              name="owner_name"
              id="org-owner-name"
              autoComplete="off"
              error={errors.owner_name}
            />
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                Zrušit
              </Button>
              <Button type="submit" disabled={busy}>
                {busy ? 'Zakládám…' : 'Založit a pozvat'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}

export function AdminOrganizationDetailPage() {
  const { orgId } = useParams()
  const url = `/api/admin/organizations/${orgId}/`
  const { data: org, error, reload } = useApi<AdminOrganizationDetail>(url)
  const [inviting, setInviting] = useState(false)
  const [message, setMessage] = useState('')
  const [saveError, setSaveError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (org) document.title = `${org.name} · Administrace`
  }, [org])

  async function save(json: Partial<OrganizationNotifySettings> & { name?: string }, text: string) {
    setBusy(true)
    setMessage('')
    setSaveError('')
    try {
      await api(url, { method: 'PATCH', json })
      setMessage(text)
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : 'Změnu se nepodařilo uložit.')
    } finally {
      setBusy(false)
      void reload()
    }
  }

  function rename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = String(new FormData(event.currentTarget).get('name')).trim()
    void save({ name }, 'Název je uložený.')
  }

  function saveDays(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void save(
      {
        reminder_after_days: Number(form.get('reminder_after_days')),
        reminder_repeat_days: Number(form.get('reminder_repeat_days')),
      },
      'Lhůty upomínek jsou uložené.',
    )
  }

  return (
    <div className="space-y-6">
      <Link
        to="/admin/organizace"
        className="inline-flex min-h-10 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        Všechny organizace
      </Link>
      {!org && (error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />)}
      {org && (
        <>
          <PageHeader
            title={org.name}
            description={`Založena ${formatDateTime(org.created_at)} · nemovitosti ${org.properties} · smlouvy ${org.leases} · nájemníci ${org.tenants}`}
          />
          {message && <Notice tone="success">{message}</Notice>}
          {saveError && <Notice tone="danger">{saveError}</Notice>}

          <Panel aria-labelledby="org-heading" className="space-y-3">
            <h2 id="org-heading" className="font-display text-xl font-bold">
              Organizace
            </h2>
            <form key={org.name} onSubmit={rename} className="flex flex-wrap items-end gap-3">
              <Field
                label="Název"
                name="name"
                id="admin-org-name"
                defaultValue={org.name}
                required
                className="min-w-64"
              />
              <Button type="submit" variant="secondary" disabled={busy}>
                Přejmenovat
              </Button>
            </form>
            <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-muted-foreground">Adresa pro bankovní avíza</dt>
              <dd className="font-medium [overflow-wrap:anywhere]">{org.inbound_address}</dd>
              <dt className="text-muted-foreground">Poslední přihlášení člena</dt>
              <dd>{org.last_login ? formatDateTime(org.last_login) : '—'}</dd>
            </dl>
          </Panel>

          <section aria-labelledby="members-heading" className="space-y-3">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <h2 id="members-heading" className="font-display text-xl font-bold">
                Lidé v organizaci
              </h2>
              <InviteButton onClick={() => setInviting(true)} />
            </div>
            <MembersTable
              base={`${url}members/`}
              canManage
              inviting={inviting}
              onInviteClose={() => {
                setInviting(false)
                void reload()
              }}
            />
          </section>

          <Panel aria-labelledby="notify-heading" className="space-y-3">
            <div>
              <h2 id="notify-heading" className="font-display text-xl font-bold">
                Upozornění nájemníkům a upomínky
              </h2>
              <p className="text-sm text-muted-foreground">
                Nastavení organizace, jinak ho mění vlastník. Osobní upozornění si nastavuje každý člen sám.
              </p>
            </div>
            {TENANT_SWITCHES.map(([key, label, hint]) => (
              <Switch
                key={key}
                id={`admin-${key}`}
                label={label}
                hint={hint}
                checked={org.settings[key]}
                disabled={busy}
                onChange={(value) => void save({ [key]: value }, `${label}: ${value ? 'zapnuto' : 'vypnuto'}.`)}
              />
            ))}
            <form
              key={`${org.settings.reminder_after_days}-${org.settings.reminder_repeat_days}`}
              onSubmit={saveDays}
              className="flex flex-wrap items-end gap-3"
            >
              <Field
                label="Upomínka po (dnech po splatnosti)"
                name="reminder_after_days"
                id="admin-reminder-after"
                type="number"
                min={1}
                max={90}
                defaultValue={org.settings.reminder_after_days}
              />
              <Field
                label="Další upomínka po (dnech)"
                name="reminder_repeat_days"
                id="admin-reminder-repeat"
                type="number"
                min={3}
                max={90}
                defaultValue={org.settings.reminder_repeat_days}
              />
              <Button type="submit" variant="secondary" disabled={busy}>
                Uložit lhůty
              </Button>
            </form>
          </Panel>
        </>
      )}
    </div>
  )
}

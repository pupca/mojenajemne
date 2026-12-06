/*
 * Nastavení in the tenant portal (#102): the login and the optional e-mails per landlord.
 * The e-mail address is managed by the landlord; a new password is set through an e-mailed link.
 */
import { useEffect, useState } from 'react'
import { ChevronLeft, CircleCheck, KeyRound } from 'lucide-react'
import { Link } from 'react-router'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Button, Notice, Panel } from '../../components/app-ui'
import { ApiError, api } from '../../lib/api'
import type { PortalAccountSettings, PortalSettingsLandlord } from '../../lib/types'
import { useApi } from '../../lib/useApi'

export function PortalSettings() {
  const { data, error, reload } = useApi<PortalAccountSettings>('/api/portal/settings/')
  useEffect(() => {
    document.title = 'Nastavení · Portál nájemníka'
  }, [])

  return (
    <>
      <Link
        to="/portal"
        className="inline-flex min-h-10 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        Zpět na smlouvu
      </Link>
      <h1 className="font-display text-2xl font-bold tracking-tight">Nastavení</h1>
      {error && <Notice tone="danger">{error}</Notice>}
      {!data && !error && <Skeleton className="h-48" />}
      {data && (
        <>
          <Login settings={data} />
          <Panel aria-labelledby="notify-heading" className="space-y-3">
            <div>
              <h2 id="notify-heading" className="font-display text-lg font-bold">
                Upozornění e-mailem
              </h2>
              <p className="text-sm text-muted-foreground">
                Mimořádné předpisy, upomínky a dokumenty k podpisu chodí vždy.
              </p>
            </div>
            {data.landlords.length === 0 && <p className="text-muted-foreground">Zatím nemáte žádnou smlouvu.</p>}
            {data.landlords.map((group) => (
              <LandlordEmails key={group.lease} group={group} onChanged={reload} />
            ))}
          </Panel>
        </>
      )}
    </>
  )
}

function Login({ settings }: { settings: PortalAccountSettings }) {
  const [state, setState] = useState<'idle' | 'busy' | 'sent'>('idle')
  const [error, setError] = useState('')

  async function sendLink() {
    setState('busy')
    setError('')
    try {
      await api('/api/auth/password/reset/', { method: 'POST', json: { email: settings.email } })
      setState('sent')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Odkaz se nepodařilo poslat.')
      setState('idle')
    }
  }

  return (
    <Panel aria-labelledby="login-heading" className="space-y-3">
      <h2 id="login-heading" className="font-display text-lg font-bold">
        Přihlášení
      </h2>
      <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-[auto_1fr]">
        <dt className="text-muted-foreground">E-mail</dt>
        <dd className="[overflow-wrap:anywhere]">
          <span className="font-medium">{settings.email}</span>
          <span className="block text-sm text-muted-foreground">Změnu e-mailu vyřídí pronajímatel.</span>
        </dd>
        <dt className="text-muted-foreground">Google</dt>
        <dd>
          {settings.google ? (
            <span className="inline-flex items-center gap-1.5">
              <CircleCheck aria-hidden="true" className="size-4 text-success-fg" />
              Propojeno, můžete se přihlásit přes Google.
            </span>
          ) : (
            <span className="text-muted-foreground">
              Nepropojeno. Přes Google se přihlásíte účtem se stejným e-mailem, propojí se sám.
            </span>
          )}
        </dd>
        <dt className="text-muted-foreground">Heslo</dt>
        <dd className="space-y-2">
          <p className="text-muted-foreground">
            {settings.has_password ? 'Heslo máte nastavené.' : 'Heslo zatím nemáte.'} Nové nastavíte odkazem, který vám
            pošleme e-mailem.
          </p>
          {state === 'sent' ? (
            <Notice tone="success">Odkaz pro nastavení hesla jsme poslali na {settings.email}.</Notice>
          ) : (
            <Button variant="secondary" disabled={state === 'busy'} onClick={() => void sendLink()}>
              <KeyRound aria-hidden="true" />
              Poslat odkaz pro nastavení hesla
            </Button>
          )}
          {error && <Notice tone="danger">{error}</Notice>}
        </dd>
      </dl>
    </Panel>
  )
}

/** The switches of one landlord; leases with the same landlord share them. */
function LandlordEmails({ group, onChanged }: { group: PortalSettingsLandlord; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const id = `notify-${group.lease}`

  async function toggle(kind: string, enabled: boolean) {
    setBusy(true)
    setError('')
    try {
      await api(`/api/portal/leases/${group.lease}/notifications/`, { method: 'PATCH', json: { [kind]: enabled } })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Nastavení se nepodařilo uložit.')
    } finally {
      setBusy(false)
      void onChanged()
    }
  }

  return (
    <section aria-labelledby={id} className="space-y-1 border-t pt-3">
      <h3 id={id} className="font-semibold">
        {group.landlord}
        <span className="font-normal text-muted-foreground"> · {group.leases.join(', ')}</span>
      </h3>
      <p className="text-sm text-muted-foreground">
        {group.email ? `Posíláme na ${group.email}.` : 'Pronajímatel nemá váš e-mail, upozornění nechodí.'}
      </p>
      {error && <Notice tone="danger">{error}</Notice>}
      {group.items.length === 0 && <p className="text-sm text-muted-foreground">Nic dalšího nejde vypnout.</p>}
      {group.items.map((item) => (
        <div key={item.kind} className="flex min-h-11 items-center gap-2">
          <Checkbox
            id={`${id}-${item.kind}`}
            checked={item.enabled}
            disabled={busy}
            onCheckedChange={(v) => void toggle(item.kind, v === true)}
          />
          <Label htmlFor={`${id}-${item.kind}`} className="text-base font-normal">
            {item.label}
          </Label>
        </div>
      ))}
    </section>
  )
}

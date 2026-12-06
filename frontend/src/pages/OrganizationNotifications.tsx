import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, Button, Field, Notice, PageHeader, Panel, ToneBadge } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { ApiError, api } from '../lib/api'
import { formatDate, formatDateTime } from '../lib/format'
import type { MyNotifySettings, NotifySettings, OrganizationNotifySettings, Reminder, SentEmail } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'

/** A reminder the server tried to send but the mail server refused. */
class SendFailed extends Error {}

type OrgFlag = keyof Pick<OrganizationNotifySettings, 'notify_tenant_payment_received' | 'reminders_enabled'>

export const TENANT_SWITCHES: [OrgFlag, string, string][] = [
  [
    'notify_tenant_payment_received',
    'Platba přijata',
    'Nájemník dostane potvrzení, že jeho platba je připsaná, a kolik ještě zbývá.',
  ],
  [
    'reminders_enabled',
    'Upomínky dlužníkům',
    'Nájemníkovi, který dluží déle než nastavenou lhůtu, odejde upomínka sama. Těsně před odesláním se znovu ověří, že pořád dluží.',
  ],
]

const MY_SWITCHES: [keyof MyNotifySettings, string, string][] = [
  ['notify_bank_review', 'Platba čeká na kontrolu', 'Platbu z banky nešlo připsat automaticky.'],
  ['notify_bank_auto', 'Platba připsána automaticky', 'Každá platba, kterou aplikace připsala sama.'],
  ['notify_tenant_signed', 'Nájemník podepsal nebo odmítl', 'Dokument podepsaný nebo odmítnutý v portálu.'],
]

/** One switch that saves itself; the server answers with the whole settings. */
export function Switch({
  id,
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  id: string
  label: string
  hint: string
  checked: boolean
  disabled?: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <div className="flex items-start gap-3 py-2">
      <Checkbox
        id={id}
        className="mt-1"
        checked={checked}
        disabled={disabled}
        aria-describedby={`${id}-hint`}
        onCheckedChange={(v) => onChange(v === true)}
      />
      <div className="grid gap-0.5">
        <Label htmlFor={id} className="text-base font-medium">
          {label}
        </Label>
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      </div>
    </div>
  )
}

function Section({
  id,
  title,
  description,
  children,
}: {
  id: string
  title: string
  description?: ReactNode
  children: ReactNode
}) {
  return (
    <Panel aria-labelledby={`${id}-heading`} className="space-y-3">
      <div>
        <h2 id={`${id}-heading`} className="font-display text-xl font-bold">
          {title}
        </h2>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
    </Panel>
  )
}

/**
 * "Upozornění a e-maily" (#44): reminders waiting for approval, every e-mail the organization sent,
 * and who gets what. Tenant e-mails and reminders are set by the owner, own e-mails by each person.
 */
export function OrganizationNotifications() {
  const { organization } = useSession()
  const base = organization ? `/api/orgs/${organization.id}/notifications/` : null
  const [failedOnly, setFailedOnly] = useState(false)
  const settings = useApi<NotifySettings>(base && `${base}settings/`)
  const reminders = useApi<Reminder[]>(base && `${base}reminders/?open=1`)
  const emails = useApi<SentEmail[]>(base && `${base}emails/${failedOnly ? '?failed=1' : ''}`)
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState('')
  useBreadcrumbs([{ label: 'Upozornění a e-maily' }])

  async function run(key: string, request: () => Promise<unknown>, text: string) {
    setBusy(key)
    setMessage('')
    setActionError('')
    try {
      const result = await request()
      setMessage(typeof result === 'string' ? result : text)
    } catch (e) {
      setActionError(e instanceof ApiError || e instanceof SendFailed ? e.message : 'Změnu se nepodařilo uložit.')
    } finally {
      setBusy('')
      void reminders.reload()
      void emails.reload()
      void settings.reload()
    }
  }

  const patch = (json: object, text: string) =>
    run('settings', () => api(`${base}settings/update/`, { method: 'PATCH', json }), text)

  const reminderAction = (r: Reminder, path: string, text: string) =>
    run(
      r.id,
      async () => {
        const done = await api<Reminder>(`${base}reminders/${r.id}/${path}/`, { method: 'POST' })
        if (done.status === 'sent') return `Upomínka odešla na ${done.tenant_email}.`
        if (done.status === 'paid') return 'Dluh je mezitím zaplacený, upomínka se neposlala.'
        if (done.status === 'failed') throw new SendFailed(done.note || 'Upomínku se nepodařilo odeslat.')
        return text
      },
      text,
    )

  function saveDays(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void patch(
      {
        organization: {
          reminder_after_days: Number(form.get('reminder_after_days')),
          reminder_repeat_days: Number(form.get('reminder_repeat_days')),
        },
      },
      'Lhůty upomínek jsou uložené.',
    )
  }

  const s = settings.data
  const owner = s?.can_edit_organization ?? false
  const loadError = settings.error || reminders.error || emails.error

  return (
    <div className="space-y-6">
      <PageHeader
        title="Upozornění a e-maily"
        description="Co čeká na odeslání, co odešlo a komu aplikace co posílá."
      />
      {message && <Notice tone="success">{message}</Notice>}
      {(loadError || actionError) && <Notice tone="danger">{loadError || actionError}</Notice>}

      <Section
        id="reminders"
        title="Upomínky"
        description={
          s && !s.organization.reminders_enabled
            ? 'Upomínky jsou vypnuté. Zapne je vlastník organizace v nastavení níže.'
            : 'Odcházejí samy dlužníkům po splatnosti. Tady jsou jen ty, které neodešly a čekají na vás.'
        }
      >
        {!reminders.data ? (
          <Skeleton className="h-16" />
        ) : reminders.data.length === 0 && s?.organization.reminders_enabled ? (
          <p className="text-muted-foreground">Žádná upomínka nečeká.</p>
        ) : null}
        {s?.organization.reminders_enabled && (
          <Button
            variant="secondary"
            disabled={busy === 'run'}
            onClick={() =>
              void run(
                'run',
                async () => {
                  const { sent, held } = await api<{ sent: number; held: number }>(`${base}reminders/run/`, {
                    method: 'POST',
                  })
                  if (!sent && !held) return 'Nikdo další nedluží déle než nastavenou lhůtu, žádná upomínka neodešla.'
                  return [sent && `Odeslané upomínky: ${sent}.`, held && `Čekají na vás: ${held}.`]
                    .filter(Boolean)
                    .join(' ')
                },
                '',
              )
            }
          >
            Odeslat upomínky teď
          </Button>
        )}
        {reminders.data && reminders.data.length > 0 && (
          <ul className="divide-y" aria-label="Upomínky, které čekají">
            {reminders.data.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="grid gap-0.5">
                  <Link to={`/smlouvy/${r.lease.id}`} className="font-semibold underline-offset-4 hover:underline">
                    {r.lease.label}
                  </Link>
                  <span className="text-sm text-muted-foreground">
                    Dluh <Amount value={r.overdue} /> po splatnosti od {formatDate(r.oldest_due)} · {r.tenant_email}
                  </span>
                  {r.note && <span className="text-sm text-danger-fg">{r.note}</span>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <ToneBadge tone={r.status === 'proposed' ? 'warning' : 'danger'}>
                    {r.status === 'sending' ? 'Nejasné, zda odešla' : r.status_label}
                  </ToneBadge>
                  {r.status === 'sending' ? (
                    <Button
                      variant="secondary"
                      disabled={busy === r.id}
                      onClick={() => reminderAction(r, 'mark-sent', 'Upomínka je zapsaná jako odeslaná.')}
                    >
                      Odešla (ověřeno)
                    </Button>
                  ) : (
                    <Button disabled={busy === r.id} onClick={() => reminderAction(r, 'send', 'Upomínka je vyřízená.')}>
                      {r.status === 'failed' ? 'Odeslat znovu' : 'Odeslat teď'}
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    className="text-muted-foreground"
                    disabled={busy === r.id}
                    onClick={() => reminderAction(r, 'dismiss', 'Upomínka je zamítnutá.')}
                  >
                    Zamítnout
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section id="emails" title="Odeslané e-maily" description="Posledních 200 e-mailů organizace.">
        <div className="flex items-center gap-2">
          <Checkbox id="failed-only" checked={failedOnly} onCheckedChange={(v) => setFailedOnly(v === true)} />
          <Label htmlFor="failed-only" className="font-normal">
            Jen neodeslané
          </Label>
        </div>
        {!emails.data ? (
          <Skeleton className="h-24" />
        ) : emails.data.length === 0 ? (
          <p className="text-muted-foreground">Zatím žádný e-mail.</p>
        ) : (
          <Table aria-label="Odeslané e-maily">
            <TableHeader>
              <TableRow>
                <TableHead>Kdy</TableHead>
                <TableHead>Druh</TableHead>
                <TableHead>Komu</TableHead>
                <TableHead>Předmět</TableHead>
                <TableHead>Stav</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {emails.data.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="whitespace-nowrap tabular">{formatDateTime(e.created_at)}</TableCell>
                  <TableCell>{e.kind_label}</TableCell>
                  <TableCell className="max-w-56 truncate" title={e.recipients}>
                    {e.recipients}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {e.subject}
                    {e.lease && (
                      <>
                        <br />
                        <Link
                          to={`/smlouvy/${e.lease.id}`}
                          className="text-sm text-muted-foreground underline-offset-4 hover:underline"
                        >
                          {e.lease.label}
                        </Link>
                      </>
                    )}
                  </TableCell>
                  <TableCell>
                    <ToneBadge tone={e.status === 'sent' ? 'success' : 'danger'}>{e.status_label}</ToneBadge>
                    {e.error && <p className="mt-1 text-sm text-danger-fg">{e.error}</p>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      <Section
        id="tenant-settings"
        title="E-maily nájemníkům"
        description={
          owner
            ? 'Platí pro celou organizaci. Nájemník si „Platba přijata“ může v portálu vypnout. Mimořádný předpis (jednorázový předpis nebo počáteční dluh) chodí vždy, stejně jako dokumenty k podpisu.'
            : 'Nastavuje vlastník organizace. Nájemník si „Platba přijata“ může v portálu vypnout. Mimořádný předpis (jednorázový předpis nebo počáteční dluh) chodí vždy, stejně jako dokumenty k podpisu.'
        }
      >
        {!s ? (
          <Skeleton className="h-24" />
        ) : (
          <>
            <div className="divide-y">
              {TENANT_SWITCHES.map(([flag, label, hint]) => (
                <Switch
                  key={flag}
                  id={flag}
                  label={label}
                  hint={hint}
                  checked={s.organization[flag]}
                  disabled={!owner || busy === 'settings'}
                  onChange={(value) =>
                    void patch({ organization: { [flag]: value } }, `${label}: ${value ? 'zapnuto' : 'vypnuto'}.`)
                  }
                />
              ))}
            </div>
            {s.organization.reminders_enabled && (
              <form onSubmit={saveDays} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
                <Field
                  label="Poslat upomínku po (dnech po splatnosti)"
                  name="reminder_after_days"
                  id="reminder_after_days"
                  type="number"
                  min={1}
                  max={90}
                  defaultValue={s.organization.reminder_after_days}
                  disabled={!owner}
                />
                <Field
                  label="Další upomínku nejdřív za (dní)"
                  name="reminder_repeat_days"
                  id="reminder_repeat_days"
                  type="number"
                  min={3}
                  max={90}
                  defaultValue={s.organization.reminder_repeat_days}
                  disabled={!owner}
                />
                {owner && (
                  <Button type="submit" variant="secondary" disabled={busy === 'settings'}>
                    Uložit lhůty
                  </Button>
                )}
              </form>
            )}
          </>
        )}
      </Section>

      <Section
        id="my-settings"
        title="Moje upozornění"
        description="E-maily, které chodí vám. Ostatním správcům se nastavení nemění."
      >
        {!s ? (
          <Skeleton className="h-24" />
        ) : (
          <div className="divide-y">
            {MY_SWITCHES.map(([flag, label, hint]) => (
              <Switch
                key={flag}
                id={flag}
                label={label}
                hint={hint}
                checked={s.mine[flag]}
                disabled={busy === 'settings'}
                onChange={(value) =>
                  void patch({ mine: { [flag]: value } }, `${label}: ${value ? 'zapnuto' : 'vypnuto'}.`)
                }
              />
            ))}
          </div>
        )}
      </Section>
    </div>
  )
}

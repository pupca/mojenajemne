/* Shared pieces of the tenant portal (#103): payment, signing, contacts, paging. */
import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { ChevronLeft, ChevronRight, Download, Mail, PenLine, Phone } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Button, Notice, Panel } from '../../components/app-ui'
import { ApiError, api } from '../../lib/api'
import { formatCzk, formatDateTime } from '../../lib/format'
import type { PortalDocument, PortalLandlord, PortalNotifySettings, PortalPage } from '../../lib/types'
import { useApi } from '../../lib/useApi'

const ROLE = { tenant: 'Nájemník', co_tenant: 'Další nájemník', landlord: 'Pronajímatel' } as const

export function documentBadge(doc: PortalDocument) {
  const s = doc.signature
  if (!s) return null
  if (s.status === 'pending' && s.my_status === 'pending')
    return { tone: 'warning' as const, label: 'Čeká na váš podpis' }
  if (s.status === 'pending') return { tone: 'info' as const, label: 'Čeká na podpis pronajímatele' }
  if (s.status === 'completed') return { tone: 'success' as const, label: 'Podepsáno' }
  if (s.status === 'declined') return { tone: 'danger' as const, label: 'Podpis odmítnut' }
  return null
}

/** What a "Zaplatit" button pays: rent (the debt or the monthly payment) or the deposit. */
export type PayTarget = {
  title: string
  amount: number
  qr: string | null
  qrLabel: string
  account: string
  variableSymbol: string
}

/**
 * Payment details with copy buttons and the QR code. On a phone the details come first: the QR
 * cannot be scanned by the phone that shows it.
 */
export function PayDialog({ target, onClose }: { target: PayTarget | null; onClose: () => void }) {
  return (
    <Dialog open={target !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-xl">
        {target && (
          <>
            <DialogHeader>
              <DialogTitle>{target.title}</DialogTitle>
              <DialogDescription>Zadejte platbu ve své bance, nebo naskenujte QR kód.</DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 sm:grid-cols-[auto_minmax(0,1fr)] sm:items-center">
              <dl className="min-w-0 divide-y sm:order-last">
                {target.account && <PayRow label="Účet" value={target.account} />}
                {target.variableSymbol && <PayRow label="Variabilní symbol" value={target.variableSymbol} />}
                <PayRow label="Částka" value={formatCzk(target.amount)} />
              </dl>
              {target.qr && (
                <figure className="justify-self-center text-center">
                  <div className="rounded-lg bg-white p-2 ring-1 ring-border">
                    <QRCodeSVG value={target.qr} size={160} role="img" aria-label={target.qrLabel} />
                  </div>
                  <figcaption className="mt-1 text-sm text-muted-foreground">QR platba</figcaption>
                </figure>
              )}
            </div>
            <DialogFooter>
              <Button variant="secondary" onClick={onClose}>
                Zavřít
              </Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

/** A card that waits for the tenant: a debt, the deposit, a signature. */
export function ActionCard({
  id,
  title,
  tone = 'warning',
  children,
}: {
  id: string
  title: string
  tone?: 'warning' | 'danger' | 'info'
  children: ReactNode
}) {
  const colors = {
    warning: 'bg-warning-bg text-warning-fg',
    danger: 'bg-danger-bg text-danger-fg',
    info: 'bg-info-bg text-info-fg',
  }
  return (
    <section aria-labelledby={id} className={`space-y-3 rounded-xl p-4 ${colors[tone]}`}>
      <h2 id={id} className="font-display text-lg font-bold">
        {title}
      </h2>
      {children}
    </section>
  )
}

export function PayRow({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="py-2">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="flex items-center justify-between gap-2 font-semibold tabular">
        <span className="min-w-0 [overflow-wrap:anywhere]">{value}</span>
        <Button
          variant="ghost"
          size="sm"
          className="min-h-8 text-primary"
          aria-label={`Zkopírovat ${label.toLowerCase()}`}
          onClick={() => {
            void navigator.clipboard?.writeText(value.replace(/\s|Kč/g, '').trim())
            setCopied(true)
          }}
        >
          {copied ? 'Zkopírováno' : 'Kopírovat'}
        </Button>
      </dd>
    </div>
  )
}

/** A phone number and an e-mail as links the phone can open; either may be missing. */
export function Reach({ phone, email }: { phone: string; email: string }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1">
      {phone && (
        <a
          href={`tel:${phone.replace(/[^+0-9]/g, '')}`}
          className="inline-flex items-center gap-1.5 font-medium text-primary underline-offset-4 hover:underline"
        >
          <Phone aria-hidden="true" className="size-4" />
          {phone}
        </a>
      )}
      {email && (
        <a
          href={`mailto:${email}`}
          className="inline-flex items-center gap-1.5 font-medium break-all text-primary underline-offset-4 hover:underline"
        >
          <Mail aria-hidden="true" className="size-4" />
          {email}
        </a>
      )}
    </div>
  )
}

/** Váš pronajímatel (#101): who the tenant rents from and whom to call. */
export function LandlordPanel({ landlord }: { landlord: PortalLandlord }) {
  const company = landlord.kind === 'company'
  const ids = [landlord.ico && `IČ ${landlord.ico}`, landlord.dic && `DIČ ${landlord.dic}`].filter(Boolean).join(' · ')
  return (
    <Panel aria-labelledby="landlord-heading" className="space-y-4">
      <div>
        <h2 id="landlord-heading" className="font-display text-lg font-bold">
          Váš pronajímatel
        </h2>
        <p className="text-sm text-muted-foreground">S dotazy k platbám, dokumentům a bytu se obraťte sem.</p>
      </div>
      <div className="space-y-1">
        <p className="font-semibold">{landlord.name}</p>
        {company && ids && <p className="text-sm text-muted-foreground">{ids}</p>}
        {landlord.address && <p className="text-sm text-muted-foreground">{landlord.address}</p>}
        <Reach phone={landlord.phone} email={landlord.email} />
      </div>
      {landlord.contacts.length > 0 && (
        <ul className="divide-y border-t" aria-label="Kontaktní osoby">
          {landlord.contacts.map((c, index) => (
            <li key={index} className="space-y-1 py-3 last:pb-0">
              <p className="font-medium">
                {c.name}
                {c.role && <span className="font-normal text-muted-foreground"> · {c.role}</span>}
              </p>
              <Reach phone={c.phone} email={c.email} />
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

/** Newer / older pages of a portal list; nothing when it fits on one page. */
export function Pager({
  label,
  data,
  onPage,
  className = '',
}: {
  label: string
  data: PortalPage<unknown>
  onPage: (page: number) => void
  className?: string
}) {
  if (data.pages <= 1) return <div className="pb-3" />
  return (
    <nav aria-label={`Stránky: ${label}`} className={`flex items-center justify-between gap-2 px-4 py-3 ${className}`}>
      <Button
        variant="secondary"
        size="sm"
        disabled={data.page <= 1}
        onClick={() => onPage(data.page - 1)}
        aria-label={`Novější: ${label}`}
      >
        <ChevronLeft aria-hidden="true" />
        Novější
      </Button>
      <span className="text-sm text-muted-foreground tabular">
        Strana {data.page} z {data.pages}
      </span>
      <Button
        variant="secondary"
        size="sm"
        disabled={data.page >= data.pages}
        onClick={() => onPage(data.page + 1)}
        aria-label={`Starší: ${label}`}
      >
        Starší
        <ChevronRight aria-hidden="true" />
      </Button>
    </nav>
  )
}

/** Optional e-mails (#44): the tenant switches off what the landlord sends; nothing shows if none. */
export function NotificationsPanel({ base }: { base: string }) {
  const { data, reload } = useApi<PortalNotifySettings>(`${base}notifications/`)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const shown = Boolean(data?.items.length)
  // The link in e-mails ends with #upozorneni; the panel appears only after loading, so scroll then.
  useEffect(() => {
    if (shown && window.location.hash === '#upozorneni') document.getElementById('upozorneni')?.scrollIntoView()
  }, [shown])
  if (!data || !shown) return null

  async function toggle(kind: string, enabled: boolean) {
    setBusy(true)
    setError('')
    try {
      await api(`${base}notifications/`, { method: 'PATCH', json: { [kind]: enabled } })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Nastavení se nepodařilo uložit.')
    } finally {
      setBusy(false)
      void reload()
    }
  }

  return (
    <Panel id="upozorneni" aria-labelledby="notify-heading" className="space-y-2">
      <h2 id="notify-heading" className="font-display text-lg font-bold">
        Upozornění e-mailem
      </h2>
      <p className="text-sm text-muted-foreground">
        {data.email ? `Posíláme na ${data.email}.` : 'Nemáte vyplněný e-mail, upozornění nechodí.'} Mimořádné předpisy,
        upomínky a dokumenty k podpisu chodí vždy.
      </p>
      {error && <Notice tone="danger">{error}</Notice>}
      {data.items.map((item) => (
        <div key={item.kind} className="flex min-h-11 items-center gap-2">
          <Checkbox
            id={`notify-${item.kind}`}
            checked={item.enabled}
            disabled={busy}
            onCheckedChange={(v) => void toggle(item.kind, v === true)}
          />
          <Label htmlFor={`notify-${item.kind}`} className="text-base font-normal">
            {item.label}
          </Label>
        </div>
      ))}
    </Panel>
  )
}

export function SignDialog({
  document: doc,
  base,
  onClose,
  onChanged,
}: {
  document: PortalDocument | null
  base: string
  onClose: () => void
  onChanged: (message: string) => Promise<void>
}) {
  const [agree, setAgree] = useState(false)
  const [declining, setDeclining] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  // The tenant signs first, then each co-tenant in this account (#80).
  const signer = doc?.signature?.next_signer ?? null
  const coTenant = signer?.role === 'co_tenant'

  function close() {
    setAgree(false)
    setDeclining(false)
    setReason('')
    setError('')
    setNotice('')
    onClose()
  }

  async function post(path: string, json: Record<string, unknown>, success: string) {
    if (!doc) return
    setBusy(true)
    setError('')
    try {
      const updated = await api<PortalDocument>(`${base}documents/${doc.id}/${path}`, {
        method: 'POST',
        json: { ...json, signer: signer?.id },
      })
      const next = updated.signature?.status === 'pending' ? updated.signature.next_signer : null
      if (path === 'sign/' && next) {
        // Stay open for the next person; the lists reload underneath.
        setAgree(false)
        setNotice(`${success} Teď podepisuje další nájemník ${next.name}.`)
        await onChanged(success)
        return
      }
      close()
      await onChanged(success)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Akci se nepodařilo provést. Zkuste to znovu.')
    } finally {
      setBusy(false)
    }
  }

  function decline(event: FormEvent) {
    event.preventDefault()
    void post('decline/', { reason }, 'Podpis jste odmítli. Pronajímatel dostal váš důvod.')
  }

  return (
    <Dialog open={doc !== null} onOpenChange={(o) => !o && close()}>
      {/* The preview shrinks to fit the window, so the sign button stays visible. */}
      <DialogContent className="flex max-h-[92dvh] flex-col overflow-y-auto sm:max-w-3xl [&>*]:shrink-0">
        {doc && (
          <>
            <DialogHeader>
              <DialogTitle className="[overflow-wrap:anywhere]">{doc.title}</DialogTitle>
              <DialogDescription>{doc.kind_label} · přečtěte si dokument celý, než ho podepíšete.</DialogDescription>
            </DialogHeader>
            {notice && <Notice tone="success">{notice}</Notice>}
            {signer && (
              <p className="font-semibold">
                {coTenant ? `Podpis dalšího nájemníka: ${signer.name}` : `Podepisuje: ${signer.name}`}
              </p>
            )}
            <iframe
              title={`Náhled dokumentu ${doc.title}`}
              src={`${doc.url}?inline=1`}
              className="hidden h-[60vh] min-h-48 w-full shrink! rounded-lg ring-1 ring-border sm:block"
            />
            <Button asChild variant="secondary" className="self-start">
              <a href={doc.url}>
                <Download aria-hidden="true" />
                Stáhnout PDF
              </a>
            </Button>
            {doc.signature && (
              <ul className="text-sm text-muted-foreground">
                {doc.signature.signers.map((s) => (
                  <li key={`${s.role}-${s.name}`}>
                    {ROLE[s.role]} {s.name}:{' '}
                    {s.status === 'signed' && s.signed_at ? `podepsáno ${formatDateTime(s.signed_at)}` : 'čeká'}
                  </li>
                ))}
              </ul>
            )}
            {error && <Notice tone="danger">{error}</Notice>}
            {!declining ? (
              <>
                <div className="flex min-h-11 items-start gap-2">
                  <Checkbox
                    id="sign-agree"
                    checked={agree}
                    onCheckedChange={(v) => setAgree(v === true)}
                    className="mt-1"
                  />
                  <Label htmlFor="sign-agree" className="text-base leading-snug font-normal">
                    {coTenant
                      ? `Já, ${signer?.name}, jsem dokument přečetl/a a souhlasím s ním.`
                      : 'Přečetl/a jsem dokument a souhlasím s ním.'}
                  </Label>
                </div>
                <p className="text-sm text-muted-foreground">
                  Podpis potvrzujete přihlášením do portálu. Uložíme čas podpisu, IP adresu a otisk dokumentu. Po
                  podpisu všech stran vám podepsané PDF přijde e-mailem.
                </p>
                <DialogFooter className="sticky -bottom-4 sm:justify-between">
                  <Button variant="link" className="px-0" onClick={() => setDeclining(true)}>
                    Nesouhlasím, odmítnout podpis
                  </Button>
                  <Button
                    disabled={busy || !agree}
                    onClick={() =>
                      void post(
                        'sign/',
                        { agree: true },
                        coTenant
                          ? `${signer?.name} podepsal/a dokument ${doc.title}.`
                          : `Dokument ${doc.title} jste podepsali.`,
                      )
                    }
                  >
                    <PenLine aria-hidden="true" />
                    {coTenant ? `Podepsat za ${signer?.name}` : 'Podepsat dokument'}
                  </Button>
                </DialogFooter>
              </>
            ) : (
              <form onSubmit={decline} className="space-y-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="decline-reason">Důvod pro pronajímatele</Label>
                  <Textarea
                    id="decline-reason"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    required
                    className="bg-card"
                  />
                </div>
                <DialogFooter className="sticky -bottom-4">
                  <Button type="button" variant="secondary" onClick={() => setDeclining(false)}>
                    Zpět
                  </Button>
                  <Button type="submit" variant="danger" disabled={busy || !reason.trim()}>
                    Odmítnout podpis
                  </Button>
                </DialogFooter>
              </form>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

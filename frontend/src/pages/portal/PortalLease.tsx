import { useEffect, useState, type FormEvent } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { ChevronLeft, ChevronRight, Download, FileCheck, FileText, Mail, PenLine, Phone } from 'lucide-react'
import { useParams } from 'react-router'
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
import { Amount, Button, Notice, Panel, StatusBadge, ToneBadge } from '../../components/app-ui'
import { PortalSkeleton } from '../../components/skeletons'
import { ApiError, api } from '../../lib/api'
import { fileSize } from '../../lib/documents'
import { formatCzk, formatDate, formatDateTime, formatMonth } from '../../lib/format'
import type {
  PortalDocument,
  PortalDocuments,
  PortalHistoryRow,
  PortalLandlord,
  PortalLease as Lease,
  PortalNotifySettings,
  PortalPage,
  PortalPayment,
} from '../../lib/types'
import { useApi } from '../../lib/useApi'

const ROLE = { tenant: 'Nájemník', co_tenant: 'Další nájemník', landlord: 'Pronajímatel' } as const

function documentBadge(doc: PortalDocument) {
  const s = doc.signature
  if (!s) return null
  if (s.status === 'pending' && s.my_status === 'pending')
    return { tone: 'warning' as const, label: 'Čeká na váš podpis' }
  if (s.status === 'pending') return { tone: 'info' as const, label: 'Čeká na podpis pronajímatele' }
  if (s.status === 'completed') return { tone: 'success' as const, label: 'Podepsáno' }
  if (s.status === 'declined') return { tone: 'danger' as const, label: 'Podpis odmítnut' }
  return null
}

export function PortalLease() {
  const { leaseId } = useParams()
  const base = `/api/portal/leases/${leaseId}/`
  const { data: lease, error, reload: reloadLease } = useApi<Lease>(base)
  // Payments and documents side by side, ten per page; the server pages them (#69).
  const [pages, setPages] = useState({ history: 1, payments: 1, documents: 1 })
  const { data: history, reload: reloadHistory } = useApi<PortalPage<PortalHistoryRow>>(
    `${base}history/?page=${pages.history}`,
  )
  const { data: payments } = useApi<PortalPage<PortalPayment>>(`${base}payments/?page=${pages.payments}`)
  const { data: documents, reload: reloadDocuments } = useApi<PortalDocuments>(
    `${base}documents/?page=${pages.documents}`,
  )
  const [signingId, setSigningId] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const signing = [...(documents?.to_sign ?? []), ...(documents?.results ?? [])].find((d) => d.id === signingId) ?? null
  const go = (list: keyof typeof pages) => (page: number) => setPages((p) => ({ ...p, [list]: page }))

  useEffect(() => {
    if (lease) document.title = `${lease.property_name} · Portál nájemníka`
  }, [lease])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!lease) return <PortalSkeleton />

  const toSign = documents?.to_sign ?? []
  async function changed(text: string) {
    setMessage(text)
    await Promise.all([reloadLease(), reloadDocuments(), reloadHistory()])
  }

  return (
    <>
      <div>
        <p className="text-sm text-muted-foreground">Dobrý den, {lease.tenant_name}</p>
        <h1 className="font-display text-2xl font-bold tracking-tight">{lease.property_name}</h1>
        <p className="text-muted-foreground">
          {[lease.address, `pronajímatel ${lease.organization}`].filter(Boolean).join(' · ')}
        </p>
      </div>

      {message && <Notice tone="success">{message}</Notice>}

      {toSign.length > 0 && (
        <section aria-labelledby="to-sign-heading" className="space-y-3 rounded-xl bg-warning-bg p-4 text-warning-fg">
          <h2 id="to-sign-heading" className="font-display text-lg font-bold">
            Čeká na váš podpis
          </h2>
          <ul className="space-y-2">
            {toSign.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{doc.title}</span>
                <Button onClick={() => setSigningId(doc.id)}>
                  <PenLine aria-hidden="true" />
                  Přečíst a podepsat
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <Panel aria-labelledby="pay-heading" className="space-y-4">
        <div>
          <h2 id="pay-heading" className="text-sm text-muted-foreground">
            {lease.outstanding
              ? lease.next_due
                ? `K úhradě, nejbližší splatnost ${formatDate(lease.next_due.date)}`
                : 'K úhradě'
              : lease.credit
                ? 'Máte přeplatek'
                : 'Vše je zaplaceno'}
          </h2>
          <p className="font-display text-4xl font-extrabold tabular">{formatCzk(lease.outstanding || lease.credit)}</p>
          {lease.overdue > 0 && (
            <p className="mt-1">
              <ToneBadge tone="danger">Po splatnosti {formatCzk(lease.overdue)}</ToneBadge>
            </p>
          )}
        </div>
        {(lease.bank_account || lease.qr_payment) && (
          <div className="grid gap-4 sm:grid-cols-[auto_1fr] sm:items-center">
            {lease.qr_payment && (
              <figure className="justify-self-center text-center">
                <div className="rounded-lg bg-white p-2 ring-1 ring-border">
                  <QRCodeSVG
                    value={lease.qr_payment}
                    size={136}
                    role="img"
                    aria-label={
                      lease.qr_for === 'monthly' ? 'QR platba na měsíční platbu' : 'QR platba na dlužnou částku'
                    }
                  />
                </div>
                <figcaption className="mt-1 text-sm text-muted-foreground">
                  {lease.qr_for === 'monthly' ? 'QR na měsíční platbu' : 'QR na dlužnou částku'}
                </figcaption>
              </figure>
            )}
            <dl className="divide-y">
              {lease.bank_account && <PayRow label="Účet" value={lease.bank_account} />}
              {lease.variable_symbol && <PayRow label="Variabilní symbol" value={lease.variable_symbol} />}
              {lease.qr_amount ? (
                <PayRow label="Částka" value={formatCzk(lease.qr_amount)} />
              ) : (
                lease.outstanding > 0 && <PayRow label="Částka" value={formatCzk(lease.outstanding)} />
              )}
            </dl>
          </div>
        )}
        {lease.monthly.length > 0 && (
          <div className="border-t pt-4">
            <h3 className="font-semibold">Měsíční platba</h3>
            <p className="text-sm text-muted-foreground">
              Platí se předem, do {lease.due_day}. dne předchozího měsíce.
            </p>
            <dl className="mt-2 grid grid-cols-[1fr_auto] gap-y-1">
              {lease.monthly.map((m) => (
                <div key={m.label} className="contents">
                  <dt>{m.label}</dt>
                  <dd className="text-right tabular">
                    <Amount value={m.amount} />
                  </dd>
                </div>
              ))}
              <dt className="border-t pt-1 font-semibold">Celkem</dt>
              <dd className="border-t pt-1 text-right font-semibold tabular">
                <Amount value={lease.monthly.reduce((sum, m) => sum + m.amount, 0)} />
              </dd>
            </dl>
          </div>
        )}
      </Panel>

      {lease.deposit && <DepositPanel lease={lease} deposit={lease.deposit} />}

      <Panel aria-labelledby="history-heading" className="p-0 sm:p-0">
        <h2 id="history-heading" className="px-4 pt-4 font-display text-lg font-bold">
          Předpisy a platby
        </h2>
        {history?.count === 0 && <p className="p-4 text-muted-foreground">Zatím žádné předpisy.</p>}
        {history && history.count > 0 && (
          <>
            <ul className="divide-y" aria-label="Předpisy">
              {history.results.map((h) => (
                <li key={h.period} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                  <span>
                    <span className="font-medium capitalize">{formatMonth(h.period)}</span>
                    <span className="block text-sm text-muted-foreground tabular">
                      Splatnost {formatDate(h.due_date)} · zaplaceno <Amount value={h.paid} /> z{' '}
                      <Amount value={h.charged} />
                    </span>
                  </span>
                  <StatusBadge status={h.status} />
                </li>
              ))}
            </ul>
            <Pager label="Předpisy" data={history} onPage={go('history')} />
          </>
        )}
        {payments && payments.count > 0 && (
          <div className="border-t px-4 pt-3">
            <h3 className="font-semibold">Přijaté platby</h3>
            <ul className="mt-1 space-y-1" aria-label="Přijaté platby">
              {payments.results.map((p) => (
                <li key={p.id} className="flex justify-between tabular">
                  <span>{formatDate(p.received_on)}</span>
                  <Amount value={p.amount} />
                </li>
              ))}
            </ul>
            <Pager label="Přijaté platby" data={payments} onPage={go('payments')} className="px-0" />
          </div>
        )}
      </Panel>

      <Panel aria-labelledby="documents-heading" className="p-0 sm:p-0">
        <h2 id="documents-heading" className="px-4 pt-4 font-display text-lg font-bold">
          Dokumenty
        </h2>
        {documents?.count === 0 && <p className="p-4 text-muted-foreground">Zatím žádné dokumenty.</p>}
        <ul className="divide-y" aria-label="Dokumenty">
          {documents?.results.map((doc) => {
            const badge = documentBadge(doc)
            const signed = doc.signature?.status === 'completed' && doc.signature.method === 'in_app'
            return (
              <li key={doc.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <FileText aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium [overflow-wrap:anywhere]">{doc.title}</span>
                  <span className="text-sm text-muted-foreground">
                    {doc.kind_label} · {formatDate(doc.created_at.slice(0, 10))} · {fileSize(doc.size)}
                  </span>
                  {badge && (
                    <span className="mt-1 block">
                      <ToneBadge tone={badge.tone}>{badge.label}</ToneBadge>
                    </span>
                  )}
                </span>
                {doc.signature?.my_status === 'pending' && doc.signature.status === 'pending' ? (
                  <Button onClick={() => setSigningId(doc.id)}>Podepsat</Button>
                ) : (
                  <Button asChild variant="secondary" size="default" className="min-h-10">
                    <a href={doc.url} aria-label={`Stáhnout ${doc.title}`}>
                      {signed ? <FileCheck aria-hidden="true" /> : <Download aria-hidden="true" />}
                      {signed ? 'Podepsané PDF' : 'Stáhnout'}
                    </a>
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
        {documents && <Pager label="Dokumenty" data={documents} onPage={go('documents')} />}
      </Panel>
      <NotificationsPanel base={base} />
      <LandlordPanel landlord={lease.landlord} />

      <SignDialog document={signing} base={base} onClose={() => setSigningId(null)} onChanged={changed} />
    </>
  )
}

/** A phone number and an e-mail as links the phone can open; either may be missing. */
function Reach({ phone, email }: { phone: string; email: string }) {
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
function LandlordPanel({ landlord }: { landlord: PortalLandlord }) {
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
function Pager({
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
function NotificationsPanel({ base }: { base: string }) {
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
        {data.email ? `Posíláme na ${data.email}.` : 'Nemáte vyplněný e-mail, upozornění nechodí.'} Upomínky a dokumenty
        k podpisu chodí vždy.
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

/** The deposit (#42): paid separately from rent, with its own QR while unpaid. */
function DepositPanel({ lease, deposit }: { lease: Lease; deposit: NonNullable<Lease['deposit']> }) {
  return (
    <Panel aria-labelledby="deposit-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="deposit-heading" className="font-display text-lg font-bold">
          Jistota
        </h2>
        <ToneBadge tone={deposit.status === 'pending' ? 'info' : 'success'}>
          {deposit.status === 'pending'
            ? deposit.due_date
              ? `K úhradě do ${formatDate(deposit.due_date)}`
              : 'K úhradě'
            : deposit.status === 'received'
              ? `Přijata ${formatDate(deposit.received_on!)}`
              : `Vrácena ${formatDate(deposit.returned_on!)}`}
        </ToneBadge>
      </div>
      <p className="font-display text-3xl font-extrabold tabular">{formatCzk(deposit.amount)}</p>
      <p className="text-sm text-muted-foreground">
        Jistota se platí zvlášť, nezapočítává se do nájemného. Po skončení nájmu se vrací.
        {deposit.status === 'returned' &&
          deposit.returned_amount !== null &&
          ` Vráceno ${formatCzk(deposit.returned_amount)}.`}
      </p>
      {deposit.qr_payment && (
        <div className="grid gap-4 sm:grid-cols-[auto_1fr] sm:items-center">
          <figure className="justify-self-center text-center">
            <div className="rounded-lg bg-white p-2 ring-1 ring-border">
              <QRCodeSVG value={deposit.qr_payment} size={136} role="img" aria-label="QR platba na jistotu" />
            </div>
            <figcaption className="mt-1 text-sm text-muted-foreground">QR na jistotu</figcaption>
          </figure>
          <dl className="divide-y">
            {lease.bank_account && <PayRow label="Účet" value={lease.bank_account} />}
            {lease.variable_symbol && <PayRow label="Variabilní symbol" value={lease.variable_symbol} />}
            <PayRow label="Částka" value={formatCzk(deposit.amount)} />
          </dl>
        </div>
      )}
    </Panel>
  )
}

function PayRow({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="flex items-center justify-between gap-2 py-2">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-2 font-semibold tabular">
        {value}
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

function SignDialog({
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

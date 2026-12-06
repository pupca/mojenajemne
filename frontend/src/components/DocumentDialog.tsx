import { useState, type FormEvent, type ReactNode } from 'react'
import { Ban, Download, FileCheck, PenLine, Send } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Button, Field, Notice, ToneBadge } from './app-ui'
import { ApiError, api } from '../lib/api'
import { formatDate, formatDateTime } from '../lib/format'
import { fileSize, signatureBadge } from '../lib/documents'
import { CoTenantSigners } from './LeasePeople'
import type { CoTenant, Lease, LeaseDocument, Signature } from '../lib/types'

const ROLE = { tenant: 'Nájemník', co_tenant: 'Další nájemník', landlord: 'Pronajímatel' } as const

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-0.5 sm:grid-cols-[10rem_1fr] sm:gap-3">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  )
}

function Signers({ signature }: { signature: Signature }) {
  return (
    <ul className="space-y-3" aria-label="Podepisující">
      {signature.signers.map((s) => (
        <li key={s.id} className="rounded-lg p-3 ring-1 ring-border">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">
              {ROLE[s.role]} {s.name}
            </span>
            <ToneBadge tone={s.status === 'signed' ? 'success' : s.status === 'declined' ? 'danger' : 'warning'}>
              {s.status === 'signed' ? 'Podepsáno' : s.status === 'declined' ? 'Odmítnuto' : 'Čeká'}
            </ToneBadge>
          </div>
          <dl className="mt-2 space-y-1 text-sm">
            {s.email && <Row label="E-mail">{s.email}</Row>}
            {s.signed_at && <Row label="Podepsáno">{formatDateTime(s.signed_at)}</Row>}
            {s.verified_by && <Row label="Ověření">{s.verified_by}</Row>}
            {s.ip_address && <Row label="IP adresa">{s.ip_address}</Row>}
            {s.declined_at && <Row label="Odmítnuto">{formatDateTime(s.declined_at)}</Row>}
            {s.decline_reason && <Row label="Důvod">{s.decline_reason}</Row>}
          </dl>
        </li>
      ))}
    </ul>
  )
}

type Mode = 'idle' | 'request' | 'external'

/** Everything about one document: details, downloads and the whole signing workflow. */
export function DocumentDialog({
  document: doc,
  url,
  contact,
  coTenants,
  onClose,
  onChanged,
  startWithRequest = false,
}: {
  document: LeaseDocument | null
  url: string
  contact: Lease['tenant_detail']
  coTenants: CoTenant[]
  onClose: () => void
  onChanged: () => Promise<void> | void
  /** Open straight on the signature request (the "Vyžádat podpis" button in the table). */
  startWithRequest?: boolean
}) {
  const [mode, setMode] = useState<Mode>(startWithRequest ? 'request' : 'idle')
  const [signNow, setSignNow] = useState(false)
  // Who is left out; everyone else signs, also co-tenants added while this stays mounted.
  const [excluded, setExcluded] = useState<string[]>([])
  const chosen = coTenants.map((c) => c.id).filter((id) => !excluded.includes(id))
  const setChosen = (ids: string[]) => setExcluded(coTenants.map((c) => c.id).filter((id) => !ids.includes(id)))
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function close() {
    setMode('idle')
    setMessage('')
    setError('')
    onClose()
  }

  async function act(path: string, success: string, json?: unknown) {
    if (!doc) return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await api(`${url}${doc.id}/${path}`, { method: 'POST', json: json ?? {} })
      setMode('idle')
      setMessage(success)
      await onChanged()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Akci se nepodařilo provést.')
    } finally {
      setBusy(false)
    }
  }

  function markSigned(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void act('signature/external/', 'Dokument je označený jako podepsaný.', {
      signed_on: form.get('signed_on') || null,
      note: String(form.get('note') ?? ''),
    })
  }

  const signature = doc?.signature ?? null
  const badge = signatureBadge(signature)
  const isPdf = doc?.content_type === 'application/pdf'
  const pendingLandlord = signature?.signers.some((s) => s.role === 'landlord' && s.status === 'pending')
  const pendingTenant = signature?.signers.some((s) => s.role !== 'landlord' && s.status === 'pending')

  return (
    <Dialog open={doc !== null} onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        {doc && (
          <>
            <DialogHeader>
              <DialogTitle className="break-words">{doc.title}</DialogTitle>
              <DialogDescription>{[doc.kind_label, doc.amendment_label].filter(Boolean).join(' · ')}</DialogDescription>
            </DialogHeader>

            <dl className="space-y-2">
              <Row label="Soubor">
                {doc.original_name} · {fileSize(doc.size)}
              </Row>
              <Row label="Nahráno">
                {formatDateTime(doc.created_at)}
                {doc.uploaded_by_name && ` · ${doc.uploaded_by_name}`}
              </Row>
              <Row label="Nájemník v portálu">{doc.published ? 'Vidí dokument' : 'Nevidí'}</Row>
            </dl>
            <div className="flex flex-wrap gap-2">
              {/* Once signed in the app, only the signed PDF can be downloaded. */}
              {signature?.signed ? (
                <Button asChild>
                  <a href={doc.url}>
                    <FileCheck aria-hidden="true" />
                    Stáhnout podepsané PDF
                  </a>
                </Button>
              ) : (
                <Button asChild variant="secondary">
                  <a href={doc.url}>
                    <Download aria-hidden="true" />
                    Stáhnout
                  </a>
                </Button>
              )}
            </div>

            <section aria-labelledby="document-signature-heading" className="space-y-3 border-t pt-4">
              <div className="flex flex-wrap items-center gap-2">
                <h3 id="document-signature-heading" className="font-display text-lg font-semibold">
                  Podpis
                </h3>
                {badge && <ToneBadge tone={badge.tone}>{badge.label}</ToneBadge>}
              </div>
              {message && <Notice tone="success">{message}</Notice>}
              {error && <Notice tone="danger">{error}</Notice>}

              {/* Not signed yet (or the last request was declined): start one of the two ways. */}
              {!doc.locked && mode === 'idle' && (
                <>
                  {signature?.status === 'declined' && <Signers signature={signature} />}
                  <p className="text-muted-foreground">
                    {signature?.status === 'declined'
                      ? 'Můžete nahrát upravenou verzi, nebo vyžádat podpis znovu.'
                      : isPdf
                        ? 'Dokument zatím není podepsaný. Vyžádejte podpis, nebo ho označte, pokud už je podepsaný (třeba na papíře).'
                        : 'Dokument zatím není podepsaný. Podpis v aplikaci jde jen u PDF; podepsaný sken můžete označit.'}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {isPdf && (
                      <Button onClick={() => setMode('request')}>
                        <Send aria-hidden="true" />
                        Vyžádat podpis
                      </Button>
                    )}
                    <Button variant="secondary" onClick={() => setMode('external')}>
                      <FileCheck aria-hidden="true" />
                      Už je podepsaný
                    </Button>
                  </div>
                </>
              )}

              {mode === 'request' && (
                <div className="space-y-3 rounded-lg p-4 ring-1 ring-border">
                  <p>
                    {contact?.email
                      ? `Podepisují obě strany: nájemník ${contact.name} v portálu nájemníka, vy tady v aplikaci. Upozornění dostane na ${contact.email}${contact.portal_status === 'none' ? ' i s pozvánkou do portálu' : ''}.`
                      : 'Nájemník smlouvy nemá e-mail. Doplňte ho v jeho detailu.'}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Od odeslání je dokument zamčený: nejde smazat, aby všichni podepsali stejný soubor. Po posledním
                    podpisu vznikne podepsané PDF se stránkou podpisů a záznamem o podpisu, přijde všem e-mailem a
                    původní verze už nepůjde stáhnout.
                  </p>
                  <CoTenantSigners idPrefix="sign" coTenants={coTenants} value={chosen} onChange={setChosen} />
                  <div className="flex min-h-11 items-center gap-2">
                    <Checkbox id="sign-now" checked={signNow} onCheckedChange={(v) => setSignNow(v === true)} />
                    <Label htmlFor="sign-now" className="text-base font-normal">
                      Podepsat hned za pronajímatele
                    </Label>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      disabled={busy || !contact?.email}
                      onClick={() =>
                        void act(
                          'signature/',
                          signNow
                            ? `Dokument jste podepsali a žádost o podpis je odeslaná na ${contact?.email}.`
                            : `Žádost o podpis je odeslaná na ${contact?.email}.`,
                          { sign_now: signNow, co_tenants: chosen },
                        )
                      }
                    >
                      {signNow ? 'Podepsat a odeslat nájemníkovi' : 'Odeslat k podpisu'}
                    </Button>
                    <Button variant="secondary" onClick={() => setMode('idle')}>
                      Zpět
                    </Button>
                  </div>
                </div>
              )}

              {mode === 'external' && (
                <form onSubmit={markSigned} className="space-y-3 rounded-lg p-4 ring-1 ring-border">
                  <p className="text-sm text-muted-foreground">
                    Pro dokument podepsaný na papíře nebo jinde. Uloží se, kdo a kdy ho označil, a dokument se zamkne.
                  </p>
                  <Field label="Podepsáno dne (nepovinné)" name="signed_on" id="external-signed-on" type="date" />
                  <Field label="Poznámka (nepovinné)" name="note" id="external-note" maxLength={300} />
                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" disabled={busy}>
                      Označit jako podepsaný
                    </Button>
                    <Button type="button" variant="secondary" onClick={() => setMode('idle')}>
                      Zpět
                    </Button>
                  </div>
                </form>
              )}

              {signature?.status === 'pending' && (
                <>
                  <p className="text-muted-foreground">
                    Vyžádáno {formatDateTime(signature.created_at)}
                    {signature.created_by && ` · ${signature.created_by}`}. Dokument je zamčený.
                  </p>
                  <Signers signature={signature} />
                  <div className="flex flex-wrap gap-2">
                    {pendingLandlord && (
                      <Button disabled={busy} onClick={() => void act('signature/sign/', 'Váš podpis je uložený.')}>
                        <PenLine aria-hidden="true" />
                        Podepsat jako pronajímatel
                      </Button>
                    )}
                    {pendingTenant && (
                      <Button
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void act('signature/remind/', 'Upozornění je odeslané znovu.')}
                      >
                        <Send aria-hidden="true" />
                        Připomenout nájemníkovi
                      </Button>
                    )}
                    <Button
                      variant="secondary"
                      disabled={busy}
                      onClick={() => void act('signature/cancel/', 'Žádost o podpis je zrušená.')}
                    >
                      <Ban aria-hidden="true" />
                      Zrušit žádost
                    </Button>
                  </div>
                </>
              )}

              {signature?.status === 'completed' && signature.method === 'in_app' && (
                <>
                  <p className="text-muted-foreground">
                    Podepsáno {signature.completed_at && formatDateTime(signature.completed_at)}. Podepsané PDF obsahuje
                    původní stránky, stránku podpisů a záznam o podpisu.
                  </p>
                  <Signers signature={signature} />
                  <dl className="space-y-1 text-sm">
                    <Row label="Otisk originálu">
                      <span className="font-mono text-xs break-all">{signature.document_sha256}</span>
                    </Row>
                    <Row label="Otisk podepsaného PDF">
                      <span className="font-mono text-xs break-all">{signature.signed_sha256}</span>
                    </Row>
                  </dl>
                </>
              )}

              {signature?.status === 'completed' && signature.method === 'external' && (
                <>
                  <dl className="space-y-1">
                    <Row label="Podepsáno dne">
                      {signature.signed_on ? formatDate(signature.signed_on) : 'neuvedeno'}
                    </Row>
                    {signature.note && <Row label="Poznámka">{signature.note}</Row>}
                    <Row label="Označil">
                      {signature.created_by || '—'} · {formatDateTime(signature.created_at)}
                    </Row>
                  </dl>
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() => void act('signature/cancel/', 'Označení podpisu je zrušené.')}
                  >
                    <Ban aria-hidden="true" />
                    Zrušit označení
                  </Button>
                </>
              )}

              {doc.signature_history.length > 0 && (
                <details className="text-sm">
                  <summary className="min-h-6 cursor-pointer text-muted-foreground">
                    Dřívější žádosti ({doc.signature_history.length})
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {doc.signature_history.map((h) => (
                      <li key={h.id}>
                        {formatDateTime(h.created_at)} · {h.method === 'external' ? 'Označení' : 'Žádost'}:{' '}
                        {h.status_label.toLowerCase()}
                        {h.decline_reason && ` („${h.decline_reason}“)`}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </section>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="secondary">Zavřít</Button>
              </DialogClose>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

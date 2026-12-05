/* Documents of a lease: contract, amendments, handover reports, settlements. Private files. */
import { useRef, useState, type FormEvent } from 'react'
import {
  Ban,
  Download,
  Eye,
  EyeOff,
  FileText,
  MoreHorizontal,
  Pencil,
  PenLine,
  Send,
  Trash2,
  Upload,
} from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Button as UiButton } from '@/components/ui/button'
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
import { Button, Field, Notice, Panel, SelectField, ToneBadge } from './app-ui'
import { ApiError, api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Amendment, DocumentKind, Lease, LeaseDocument, Signature } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'

const DOCUMENT_KINDS: [DocumentKind, string][] = [
  ['contract', 'Nájemní smlouva'],
  ['amendment', 'Dodatek'],
  ['handover', 'Předávací protokol'],
  ['settlement', 'Vyúčtování'],
  ['other', 'Jiný dokument'],
]

function fileSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} kB`
  return `${(bytes / 1024 / 1024).toLocaleString('cs-CZ', { maximumFractionDigits: 1 })} MB`
}

function uploadError(e: unknown) {
  if (e instanceof ApiError && e.data && typeof e.data === 'object') {
    const data = e.data as Record<string, unknown>
    const first = data.file ?? data.amendment ?? data.kind ?? data.title
    if (first) return String(Array.isArray(first) ? first[0] : first)
  }
  return 'nahrání selhalo'
}

export function LeaseDocuments({ base, contact }: { base: string; contact: Lease['contact_detail'] }) {
  const url = `${base}documents/`
  const { data: documents, error, reload } = useApi<LeaseDocument[]>(url)
  const { data: amendments } = useApi<Amendment[]>(`${base}amendments/`)
  const input = useRef<HTMLInputElement>(null)
  const [kind, setKind] = useState<DocumentKind>('contract')
  const [amendment, setAmendment] = useState('')
  const [progress, setProgress] = useState('')
  const [failed, setFailed] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const [editing, setEditing] = useState<LeaseDocument | null>(null)
  const [deleting, setDeleting] = useState<LeaseDocument | null>(null)
  const [signing, setSigning] = useState<LeaseDocument | null>(null)
  const [actionError, setActionError] = useState('')

  const done = (text: string) => {
    setFailed([])
    setActionError('')
    setSigning(null)
    setEditing(null)
    setDeleting(null)
    setMessage(text)
    void reload()
  }

  async function uploadFiles(files: FileList) {
    const list = [...files]
    const errors: string[] = []
    for (const [i, file] of list.entries()) {
      setProgress(`Nahrávám ${i + 1} z ${list.length}…`)
      const body = new FormData()
      body.append('file', file)
      body.append('kind', kind)
      if (amendment) body.append('amendment', amendment)
      try {
        await api(url, { method: 'POST', body })
      } catch (e) {
        errors.push(`${file.name}: ${uploadError(e)}`)
      }
    }
    setProgress('')
    if (input.current) input.current.value = ''
    const ok = list.length - errors.length
    done(ok ? `Nahráno ${ok} ${ok === 1 ? 'dokument' : ok < 5 ? 'dokumenty' : 'dokumentů'}.` : '')
    setFailed(errors)
  }

  async function signatureAction(doc: LeaseDocument, path: string, success: string) {
    try {
      await api(`${url}${doc.id}/${path}`, { method: 'POST' })
      done(success)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : 'Akci se nepodařilo provést.')
    }
  }

  async function togglePublished(doc: LeaseDocument) {
    await api(`${url}${doc.id}/`, { method: 'PATCH', json: { published: !doc.published } })
    done(doc.published ? `${doc.title} je skrytý před nájemníkem.` : `${doc.title} uvidí nájemník v portálu.`)
  }

  return (
    <Panel aria-labelledby="documents-heading" className="space-y-4">
      <div>
        <h2 id="documents-heading" className="font-display text-2xl font-bold">
          Dokumenty
        </h2>
        <p className="text-sm text-muted-foreground">
          Smlouva, dodatky, předávací protokoly a vyúčtování. Soubory jsou soukromé, nájemník uvidí jen zveřejněné.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <SelectField
          label="Typ"
          name="document-kind"
          id="document-kind"
          value={kind}
          onChange={(e) => setKind(e.target.value as DocumentKind)}
        >
          {DOCUMENT_KINDS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        {amendments && amendments.length > 0 && (
          <SelectField
            label="K dodatku (nepovinné)"
            name="document-amendment"
            id="document-amendment"
            value={amendment}
            onChange={(e) => setAmendment(e.target.value)}
          >
            <option value="">Bez dodatku</option>
            {amendments.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </SelectField>
        )}
        <input
          ref={input}
          id="document-upload"
          aria-label="Vybrat soubory k nahrání"
          tabIndex={-1}
          type="file"
          multiple
          accept=".pdf,.docx,.jpg,.jpeg,.png"
          className="sr-only"
          onChange={(e) => e.target.files?.length && void uploadFiles(e.target.files)}
        />
        <Button variant="secondary" onClick={() => input.current?.click()} disabled={Boolean(progress)}>
          <Upload aria-hidden="true" />
          {progress || 'Nahrát soubory'}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">PDF, DOCX, JPG nebo PNG do 20 MB. Můžete vybrat více souborů.</p>

      {message && <Notice tone="success">{message}</Notice>}
      {failed.length > 0 && (
        <Notice tone="danger">
          {failed.map((line) => (
            <span key={line} className="block">
              {line}
            </span>
          ))}
        </Notice>
      )}
      {error && <Notice tone="danger">{error}</Notice>}
      {actionError && <Notice tone="danger">{actionError}</Notice>}

      {documents?.length === 0 && <p className="text-muted-foreground">Zatím žádné dokumenty.</p>}
      {documents && documents.length > 0 && (
        <ul className="divide-y rounded-lg ring-1 ring-border" aria-label="Dokumenty ke smlouvě">
          {documents.map((doc) => (
            <li key={doc.id} className="flex items-center gap-3 px-4 py-3">
              <FileText aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <a href={doc.url} className="inline-flex min-h-6 items-center font-semibold break-all hover:underline">
                  {doc.title}
                </a>
                <p className="text-sm text-muted-foreground">
                  {[doc.kind_label, doc.amendment_label, fileSize(doc.size), formatDate(doc.created_at.slice(0, 10))]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                {doc.signature && <SignatureStatus signature={doc.signature} />}
              </div>
              {doc.published && (
                <ToneBadge tone="info" className="hidden sm:inline-flex">
                  Vidí nájemník
                </ToneBadge>
              )}
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <UiButton variant="ghost" size="icon-sm" aria-label={`Akce pro ${doc.title}`}>
                    <MoreHorizontal aria-hidden="true" />
                  </UiButton>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem asChild>
                    <a href={doc.url}>
                      <Download aria-hidden="true" />
                      Stáhnout
                    </a>
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => setEditing(doc)}>
                    <Pencil aria-hidden="true" />
                    Upravit
                  </DropdownMenuItem>
                  {!doc.locked && doc.content_type === 'application/pdf' && (
                    <DropdownMenuItem onSelect={() => setSigning(doc)}>
                      <Send aria-hidden="true" />
                      Vyžádat podpis
                    </DropdownMenuItem>
                  )}
                  {doc.signature?.status === 'pending' &&
                    doc.signature.signers.some((s) => s.role === 'landlord' && s.status === 'pending') && (
                      <DropdownMenuItem
                        onSelect={() =>
                          void signatureAction(doc, 'signature/sign/', `${doc.title}: váš podpis je uložený.`)
                        }
                      >
                        <PenLine aria-hidden="true" />
                        Podepsat jako pronajímatel
                      </DropdownMenuItem>
                    )}
                  {doc.signature?.status === 'pending' &&
                    doc.signature.signers.some((s) => s.role === 'tenant' && s.status === 'pending') && (
                      <DropdownMenuItem
                        onSelect={() =>
                          void signatureAction(doc, 'signature/resend/', 'Nový odkaz k podpisu je odeslaný.')
                        }
                      >
                        <Send aria-hidden="true" />
                        Poslat odkaz znovu
                      </DropdownMenuItem>
                    )}
                  {doc.signature?.status === 'pending' && (
                    <DropdownMenuItem
                      onSelect={() => void signatureAction(doc, 'signature/cancel/', 'Žádost o podpis je zrušená.')}
                    >
                      <Ban aria-hidden="true" />
                      Zrušit žádost o podpis
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem onSelect={() => void togglePublished(doc)}>
                    {doc.published ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
                    {doc.published ? 'Skrýt před nájemníkem' : 'Zveřejnit nájemníkovi'}
                  </DropdownMenuItem>
                  {!doc.locked && (
                    <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(doc)}>
                      <Trash2 aria-hidden="true" />
                      Smazat
                    </DropdownMenuItem>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
          ))}
        </ul>
      )}

      <EditDocumentDialog
        document={editing}
        url={url}
        amendments={amendments ?? []}
        onClose={() => setEditing(null)}
        onDone={done}
      />
      <RequestSignatureDialog
        document={signing}
        url={url}
        contact={contact}
        onClose={() => setSigning(null)}
        onDone={done}
      />
      <DeleteDocumentDialog document={deleting} url={url} onClose={() => setDeleting(null)} onDone={done} />
    </Panel>
  )
}

function EditDocumentDialog({
  document,
  url,
  amendments,
  onClose,
  onDone,
}: {
  document: LeaseDocument | null
  url: string
  amendments: Amendment[]
  onClose: () => void
  onDone: (m: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!document) return
    const form = new FormData(event.currentTarget)
    const payload = {
      title: String(form.get('title')).trim(),
      kind: form.get('kind'),
      amendment: form.get('amendment') ? Number(form.get('amendment')) : null,
    }
    run(async () => {
      const saved = await api<LeaseDocument>(`${url}${document.id}/`, { method: 'PATCH', json: payload })
      return `Dokument ${saved.title} je uložený.`
    })
  }
  return (
    <Dialog open={document !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form key={document?.id} onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Upravit dokument</DialogTitle>
            <DialogDescription>{document?.original_name}</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field label="Název" name="title" id="document-title" defaultValue={document?.title} error={errors.title} />
          <SelectField
            label="Typ"
            name="kind"
            id="document-edit-kind"
            defaultValue={document?.kind}
            error={errors.kind}
          >
            {DOCUMENT_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {amendments.length > 0 && (
            <SelectField
              label="K dodatku"
              name="amendment"
              id="document-edit-amendment"
              defaultValue={document?.amendment ?? ''}
              error={errors.amendment}
            >
              <option value="">Bez dodatku</option>
              {amendments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                </option>
              ))}
            </SelectField>
          )}
          <DialogFooter>
            <Button type="button" variant="secondary" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? 'Ukládám…' : 'Uložit'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteDocumentDialog({
  document,
  url,
  onClose,
  onDone,
}: {
  document: LeaseDocument | null
  url: string
  onClose: () => void
  onDone: (m: string) => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove() {
    if (!document) return
    setBusy(true)
    setError('')
    try {
      await api(`${url}${document.id}/`, { method: 'DELETE' })
      onDone(`Dokument ${document.title} je smazaný.`)
    } catch {
      setError('Dokument se nepodařilo smazat.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog open={document !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Smazat dokument {document?.title}?</DialogTitle>
          <DialogDescription>Soubor se smaže a nepůjde obnovit.</DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Ponechat</Button>
          </DialogClose>
          <Button variant="danger" disabled={busy} onClick={() => void remove()}>
            Smazat dokument
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function SignatureStatus({ signature }: { signature: Signature }) {
  const signed = signature.signers.filter((s) => s.status === 'signed').length
  const tone = signature.status === 'completed' ? 'success' : signature.status === 'declined' ? 'danger' : 'warning'
  const label =
    signature.status === 'pending' ? `Čeká na podpis · ${signed} z ${signature.signers.length}` : signature.status_label
  return (
    <div className="mt-2 space-y-1 text-sm">
      <ToneBadge tone={tone}>{label}</ToneBadge>
      <ul className="space-y-0.5 text-muted-foreground">
        {signature.signers.map((s) => (
          <li key={s.id}>
            {s.role === 'landlord' ? 'Pronajímatel' : 'Nájemník'} {s.name}:{' '}
            {s.status === 'signed'
              ? `podepsáno ${formatDate(s.signed_at!.slice(0, 10))}`
              : s.status === 'declined'
                ? `odmítnuto${s.decline_reason ? ` („${s.decline_reason}“)` : ''}`
                : 'čeká'}
          </li>
        ))}
      </ul>
    </div>
  )
}

function RequestSignatureDialog({
  document,
  url,
  contact,
  onClose,
  onDone,
}: {
  document: LeaseDocument | null
  url: string
  contact: Lease['contact_detail']
  onClose: () => void
  onDone: (m: string) => void
}) {
  const [landlord, setLandlord] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function send() {
    if (!document) return
    setBusy(true)
    setError('')
    try {
      await api(`${url}${document.id}/signature/`, { method: 'POST', json: { landlord_signs: landlord } })
      onDone(`Žádost o podpis je odeslaná na ${contact?.email}.`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Žádost se nepodařilo odeslat.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={document !== null}
      onOpenChange={(o) => {
        if (!o) {
          setError('')
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Vyžádat podpis: {document?.title}</DialogTitle>
          <DialogDescription>
            {contact?.email
              ? `Kontaktní osoba ${contact.name} dostane na ${contact.email} odkaz. Podpis potvrdí kódem z e-mailu.`
              : 'Kontaktní osoba smlouvy nemá e-mail. Doplňte ho u nájemníka.'}
          </DialogDescription>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">
          Od odeslání je dokument zamčený: nejde smazat ani vyměnit, aby všichni podepsali stejný soubor.
        </p>
        <div className="flex min-h-11 items-center gap-2">
          <Checkbox id="landlord-signs" checked={landlord} onCheckedChange={(v) => setLandlord(v === true)} />
          <Label htmlFor="landlord-signs" className="text-base font-normal">
            Podepíšu i já jako pronajímatel
          </Label>
        </div>
        {error && <Notice tone="danger">{error}</Notice>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary">Zrušit</Button>
          </DialogClose>
          <Button disabled={busy || !contact?.email} onClick={() => void send()}>
            Odeslat k podpisu
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

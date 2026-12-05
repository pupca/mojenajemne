/* Documents of a lease: contract, amendments, handover reports, settlements. Private files. */
import { useRef, useState, type FormEvent } from 'react'
import { Download, Eye, EyeOff, FileSignature, FileText, MoreHorizontal, Pencil, Trash2, Upload } from 'lucide-react'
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
import { DocumentDialog } from './DocumentDialog'
import { fileSize, signatureBadge } from '../lib/documents'
import { ApiError, api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Amendment, DocumentKind, Lease, LeaseDocument } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'

const DOCUMENT_KINDS: [DocumentKind, string][] = [
  ['contract', 'Nájemní smlouva'],
  ['amendment', 'Dodatek'],
  ['handover', 'Předávací protokol'],
  ['settlement', 'Vyúčtování'],
  ['other', 'Jiný dokument'],
]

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
  const [detailId, setDetailId] = useState<number | null>(null)
  const [alreadySigned, setAlreadySigned] = useState(false)
  const [signedOn, setSignedOn] = useState('')
  const detail = documents?.find((d) => d.id === detailId) ?? null

  const done = (text: string) => {
    setFailed([])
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
      if (alreadySigned) {
        body.append('signed', '1')
        if (signedOn) body.append('signed_on', signedOn)
      }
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
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="flex min-h-11 items-center gap-2">
          <Checkbox id="upload-signed" checked={alreadySigned} onCheckedChange={(v) => setAlreadySigned(v === true)} />
          <Label htmlFor="upload-signed" className="text-base font-normal">
            Nahrávám už podepsané dokumenty
          </Label>
        </div>
        {alreadySigned && (
          <Field
            label="Podepsáno dne (nepovinné)"
            name="upload-signed-on"
            id="upload-signed-on"
            type="date"
            value={signedOn}
            onChange={(e) => setSignedOn(e.target.value)}
          />
        )}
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

      {documents?.length === 0 && <p className="text-muted-foreground">Zatím žádné dokumenty.</p>}
      {documents && documents.length > 0 && (
        <ul className="divide-y rounded-lg ring-1 ring-border" aria-label="Dokumenty ke smlouvě">
          {documents.map((doc) => (
            <li key={doc.id} className="flex items-center gap-3 px-4 py-3">
              <FileText aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <button
                  type="button"
                  onClick={() => setDetailId(doc.id)}
                  className="inline-flex min-h-6 items-center text-left font-semibold break-all hover:underline"
                >
                  {doc.title}
                </button>
                <p className="text-sm text-muted-foreground">
                  {[doc.kind_label, doc.amendment_label, fileSize(doc.size), formatDate(doc.created_at.slice(0, 10))]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                {signatureBadge(doc.signature) && (
                  <ToneBadge tone={signatureBadge(doc.signature)!.tone} className="mt-1">
                    {signatureBadge(doc.signature)!.label}
                  </ToneBadge>
                )}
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
                  <DropdownMenuItem onSelect={() => setDetailId(doc.id)}>
                    <FileSignature aria-hidden="true" />
                    Detail a podpis
                  </DropdownMenuItem>
                  <DropdownMenuItem onSelect={() => setEditing(doc)}>
                    <Pencil aria-hidden="true" />
                    Upravit
                  </DropdownMenuItem>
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
      <DocumentDialog
        document={detail}
        url={url}
        contact={contact}
        onClose={() => setDetailId(null)}
        onChanged={reload}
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

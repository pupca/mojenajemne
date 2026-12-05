/* Property parameters, photos and the listing ("inzerát") on the property detail. */
import { useRef, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Check, Copy, Download, ImagePlus, Megaphone, Pencil, Trash2 } from 'lucide-react'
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
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { ApiError, api } from '../lib/api'
import { formatCzk, formatDate, parseCzk } from '../lib/format'
import type { Listing, PropertyDetail, PropertyPhoto } from '../lib/types'
import { useSubmit } from '../lib/useSubmit'
import { Field, Notice, Panel, ToneBadge } from './app-ui'

const areaText = (area: string) => `${Number(area).toLocaleString('cs-CZ')} m²`
const floorText = (floor: number) => (floor === 0 ? 'přízemí' : `${floor}.`)

export function PropertyParameters({
  prop,
  url,
  onSaved,
}: {
  prop: PropertyDetail
  url: string
  onSaved: (m: string) => void
}) {
  const [editing, setEditing] = useState(false)
  const rows: [string, string | null][] = [
    ['Dispozice', prop.layout || null],
    ['Plocha', prop.area ? areaText(prop.area) : null],
    ['Podlaží', prop.floor !== null ? floorText(prop.floor) : null],
    ['Nabízené nájemné', prop.asking_rent !== null ? `${formatCzk(prop.asking_rent)} měsíčně` : null],
    ['Zálohy na služby', prop.asking_services !== null ? formatCzk(prop.asking_services) : null],
    ['Volné od', prop.available_from ? formatDate(prop.available_from) : null],
  ]
  return (
    <Panel aria-labelledby="params-heading" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="params-heading" className="font-display text-lg font-bold">
          Parametry a nabídka
        </h2>
        <Button variant="outline" size="sm" onClick={() => setEditing(true)}>
          <Pencil aria-hidden="true" />
          Upravit parametry
        </Button>
      </div>
      <dl className="grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-3">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className={value ? 'font-medium tabular' : 'text-muted-foreground'}>{value ?? 'neuvedeno'}</dd>
          </div>
        ))}
      </dl>
      {prop.description && <p className="whitespace-pre-line text-muted-foreground">{prop.description}</p>}
      <ParametersDialog
        open={editing}
        prop={prop}
        url={url}
        onClose={() => setEditing(false)}
        onDone={(m) => {
          setEditing(false)
          onSaved(m)
        }}
      />
    </Panel>
  )
}

function ParametersDialog({
  open,
  prop,
  url,
  onClose,
  onDone,
}: {
  open: boolean
  prop: PropertyDetail
  url: string
  onClose: () => void
  onDone: (m: string) => void
}) {
  const { busy, error, errors, setErrors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    const local: Record<string, string> = {}
    const money = (name: string) => {
      if (!text(name)) return null
      const value = parseCzk(text(name))
      if (value === null) local[name] = 'Zadejte částku, například 18 500.'
      return value
    }
    const area = text('area').replace(',', '.')
    if (area && !(Number(area) > 0)) local.area = 'Zadejte plochu v m², například 54.'
    const payload = {
      layout: text('layout'),
      area: area || null,
      floor: text('floor') === '' ? null : Number(text('floor')),
      asking_rent: money('asking_rent'),
      asking_services: money('asking_services'),
      available_from: text('available_from') || null,
      description: text('description'),
    }
    if (Object.keys(local).length) {
      setErrors(local)
      return
    }
    run(async () => {
      await api(url, { method: 'PATCH', json: payload })
      return 'Parametry jsou uložené.'
    })
  }
  const kc = (v: number | null) => (v === null ? '' : String(v / 100))
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-xl">
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Parametry a nabídka</DialogTitle>
            <DialogDescription>Údaje pro inzerát. Vyplňte jen to, co chcete zveřejnit.</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <div className="grid gap-4 sm:grid-cols-3">
            <Field
              label="Dispozice"
              name="layout"
              id="p-layout"
              placeholder="2+kk"
              defaultValue={prop.layout}
              error={errors.layout}
            />
            <Field
              label="Plocha (m²)"
              name="area"
              id="p-area"
              inputMode="decimal"
              defaultValue={prop.area ? String(Number(prop.area)) : ''}
              error={errors.area}
            />
            <Field
              label="Podlaží"
              name="floor"
              id="p-floor"
              type="number"
              min={-5}
              max={200}
              defaultValue={prop.floor ?? ''}
              error={errors.floor}
            />
            <Field
              label="Nájemné (Kč)"
              name="asking_rent"
              id="p-rent"
              inputMode="decimal"
              defaultValue={kc(prop.asking_rent)}
              error={errors.asking_rent}
            />
            <Field
              label="Zálohy (Kč)"
              name="asking_services"
              id="p-services"
              inputMode="decimal"
              defaultValue={kc(prop.asking_services)}
              error={errors.asking_services}
            />
            <Field
              label="Volné od"
              name="available_from"
              id="p-from"
              type="date"
              defaultValue={prop.available_from ?? ''}
              error={errors.available_from}
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="p-description">Popis</Label>
            <Textarea id="p-description" name="description" rows={4} defaultValue={prop.description} />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Ukládám…' : 'Uložit'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function PropertyPhotos({
  prop,
  url,
  onChanged,
}: {
  prop: PropertyDetail
  url: string
  onChanged: (m: string) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [progress, setProgress] = useState('')
  const [errors, setErrors] = useState<string[]>([])
  const [deleting, setDeleting] = useState<PropertyPhoto | null>(null)
  const photosUrl = `${url}photos/`

  async function uploadFiles(files: FileList) {
    const list = [...files]
    const failed: string[] = []
    for (const [i, file] of list.entries()) {
      setProgress(`Nahrávám ${i + 1} z ${list.length}…`)
      const body = new FormData()
      body.append('image', file)
      try {
        await api(photosUrl, { method: 'POST', body })
      } catch (e) {
        const reason =
          e instanceof ApiError && e.data && typeof e.data === 'object' && 'image' in e.data
            ? String(e.data.image)
            : 'nahrání selhalo'
        failed.push(`${file.name}: ${reason}`)
      }
    }
    setProgress('')
    setErrors(failed)
    if (input.current) input.current.value = ''
    const ok = list.length - failed.length
    onChanged(ok ? `Nahráno ${ok} ${ok === 1 ? 'fotka' : ok < 5 ? 'fotky' : 'fotek'}.` : '')
  }

  async function move(index: number, by: number) {
    const ids = prop.photos.map((p) => p.id)
    const [id] = ids.splice(index, 1)
    ids.splice(index + by, 0, id)
    await api(`${photosUrl}reorder/`, { method: 'POST', json: { order: ids } })
    onChanged(index + by === 0 ? 'Titulní fotka je změněná.' : 'Pořadí fotek je uložené.')
  }

  return (
    <Panel aria-labelledby="photos-heading" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="photos-heading" className="font-display text-lg font-bold">
            Fotky
          </h2>
          <p className="text-sm text-muted-foreground">
            Fotky jsou soukromé. Před uložením z nich odstraníme polohu a údaje o fotoaparátu.
          </p>
        </div>
        <input
          ref={input}
          id="photo-upload"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          className="sr-only"
          onChange={(e) => e.target.files?.length && void uploadFiles(e.target.files)}
        />
        <Button asChild variant="outline" size="sm" disabled={Boolean(progress)}>
          <label htmlFor="photo-upload" className="cursor-pointer">
            <ImagePlus aria-hidden="true" />
            {progress || 'Nahrát fotky'}
          </label>
        </Button>
      </div>
      {errors.length > 0 && <Notice tone="danger">Některé fotky se nenahrály: {errors.join('; ')}</Notice>}
      {prop.photos.length === 0 ? (
        <p className="rounded-lg border border-dashed p-6 text-center text-muted-foreground">
          Zatím žádné fotky. První nahraná fotka bude titulní.
        </p>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {prop.photos.map((photo, i) => (
            <li key={photo.id} className="overflow-hidden rounded-lg bg-muted ring-1 ring-border">
              <div className="relative aspect-[4/3]">
                <img
                  src={photo.url}
                  alt={`Fotka ${i + 1} z ${prop.photos.length}, ${prop.name}`}
                  className="size-full object-cover"
                  loading="lazy"
                />
                {i === 0 && (
                  <ToneBadge tone="brand" className="absolute top-2 left-2">
                    Titulní
                  </ToneBadge>
                )}
              </div>
              <div className="flex items-center justify-between gap-1 bg-card p-1">
                <span className="flex">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Posunout fotku ${i + 1} dopředu`}
                    disabled={i === 0}
                    onClick={() => void move(i, -1)}
                  >
                    <ArrowLeft aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Posunout fotku ${i + 1} dozadu`}
                    disabled={i === prop.photos.length - 1}
                    onClick={() => void move(i, 1)}
                  >
                    <ArrowRight aria-hidden="true" />
                  </Button>
                </span>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="text-danger-fg"
                  aria-label={`Smazat fotku ${i + 1}`}
                  onClick={() => setDeleting(photo)}
                >
                  <Trash2 aria-hidden="true" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={deleting !== null} onOpenChange={(o) => !o && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Smazat fotku?</DialogTitle>
            <DialogDescription>Fotka se trvale odstraní a nepůjde obnovit.</DialogDescription>
          </DialogHeader>
          {deleting && <img src={deleting.url} alt="Fotka ke smazání" className="max-h-60 rounded-lg object-contain" />}
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" className="h-10 px-4">
                Ponechat
              </Button>
            </DialogClose>
            <Button
              className="h-10 bg-destructive px-4 text-white hover:bg-destructive/90"
              onClick={async () => {
                await api(`${photosUrl}${deleting!.id}/`, { method: 'DELETE' })
                setDeleting(null)
                onChanged('Fotka je smazaná.')
              }}
            >
              Smazat fotku
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  )
}

/** Listing card: prominent for a vacant property, opens a dialog with editable text and the photo ZIP. */
export function ListingCard({ prop, url }: { prop: PropertyDetail; url: string }) {
  const [open, setOpen] = useState(false)
  const [listing, setListing] = useState<Listing | null>(null)
  const [text, setText] = useState('')
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const vacant = prop.occupancy === 'vacant'

  async function prepare() {
    setOpen(true)
    setCopied(false)
    setError('')
    try {
      const data = await api<Listing>(`${url}listing/`)
      setListing(data)
      setText(data.text)
    } catch {
      setError('Inzerát se nepodařilo připravit.')
    }
  }

  return (
    <Panel
      aria-labelledby="listing-heading"
      className={vacant ? 'space-y-3 bg-brand/60 ring-brand-foreground/20' : 'space-y-3 bg-muted/40 shadow-none'}
    >
      <h2 id="listing-heading" className="flex items-center gap-2 font-display text-lg font-bold">
        <Megaphone aria-hidden="true" className="size-5 text-brand-foreground" />
        Inzerát
      </h2>
      <p className="text-sm text-muted-foreground">
        {vacant
          ? 'Připravte text a fotky pro Facebook nebo realitní server. Zveřejníte je sami.'
          : 'Nemovitost je pronajatá. Inzerát můžete připravit dopředu.'}
      </p>
      <p className="text-sm">
        {prop.photo_count}{' '}
        {prop.photo_count === 1 ? 'fotka' : prop.photo_count > 1 && prop.photo_count < 5 ? 'fotky' : 'fotek'}
        {prop.asking_rent !== null ? ` · ${formatCzk(prop.asking_rent)} měsíčně` : ' · bez ceny'}
      </p>
      <Button variant={vacant ? 'default' : 'outline'} className="h-10 w-full px-4" onClick={() => void prepare()}>
        Připravit inzerát
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>Inzerát: {prop.name}</DialogTitle>
            <DialogDescription>
              Text můžete upravit. Zkopírujte ho a vložte s fotkami do příspěvku na Facebooku nebo na realitní server.
            </DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <div className="grid gap-1.5">
            <Label htmlFor="listing-text">Text inzerátu</Label>
            <Textarea
              id="listing-text"
              rows={12}
              value={text}
              onChange={(e) => {
                setText(e.target.value)
                setCopied(false)
              }}
              className="max-h-[45dvh] font-sans"
            />
          </div>
          {prop.photos.length > 0 && (
            <ul className="flex flex-wrap gap-2" aria-label="Fotky do inzerátu">
              {prop.photos.map((photo, i) => (
                <li key={photo.id} className="shrink-0">
                  <img src={photo.url} alt={`Fotka ${i + 1}`} className="h-16 w-24 rounded-md object-cover" />
                </li>
              ))}
            </ul>
          )}
          <DialogFooter className="flex-wrap gap-2">
            <Button asChild variant="outline" className="h-10 px-4" aria-disabled={!listing?.photo_count}>
              <a href={listing?.photo_count ? `${url}photos-zip/` : undefined} download>
                <Download aria-hidden="true" />
                Stáhnout fotky (ZIP)
              </a>
            </Button>
            <Button
              className="h-10 px-4"
              disabled={!text}
              onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true))}
            >
              {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
              {copied ? 'Zkopírováno' : 'Kopírovat text'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  )
}

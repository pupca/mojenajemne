import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { Building2, MoreHorizontal, Pencil, Plus, Trash2 } from 'lucide-react'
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
import { Field, Notice, PageHeader, Panel, SelectField } from '../components/app-ui'
import { OccupancyBadge, PROPERTY_KINDS, TenantLink, propertyKindLabel } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { ApiError, api } from '../lib/api'
import { formatCzk, formatDate } from '../lib/format'
import type { Property } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

export function Properties() {
  const { organization } = useSession()
  const navigate = useNavigate()
  const base = `/api/orgs/${organization?.id}/properties/`
  const { data: properties, error, reload } = useApi<Property[]>(organization ? base : null)
  const [editing, setEditing] = useState<Property | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Property | null>(null)
  const location = useLocation()
  const [message, setMessage] = useState<string>((location.state as { message?: string } | null)?.message ?? '')
  useBreadcrumbs([{ label: 'Nemovitosti' }])

  const done = (text: string) => {
    setEditing(null)
    setDeleting(null)
    setMessage(text)
    void reload()
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Nemovitosti"
        description="Byty, domy, garáže a stání, které pronajímáte."
        actions={
          <Button className="h-10 px-4 hover:bg-primary-hover" onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            Nová nemovitost
          </Button>
        }
      />
      {message && <Notice tone="success">{message}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}
      {!properties && !error && <Skeleton className="h-40 w-full" />}
      {properties?.length === 0 && (
        <Panel>
          <p>Zatím tu není žádná nemovitost. Založte první byt, garáž nebo stání.</p>
        </Panel>
      )}
      {properties && properties.length > 0 && (
        <div className="overflow-hidden rounded-xl bg-card shadow-xs ring-1 ring-border">
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Nemovitost</TableHead>
                <TableHead className="hidden md:table-cell">Typ</TableHead>
                <TableHead>Stav</TableHead>
                <TableHead className="hidden lg:table-cell">Nájemník</TableHead>
                <TableHead className="pr-4 text-right">
                  <span className="sr-only">Akce</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {properties.map((p) => (
                <TableRow key={p.id} className="cursor-pointer" onClick={() => navigate(`/nemovitosti/${p.id}`)}>
                  <TableCell className="py-3 pl-4 whitespace-normal">
                    <div className="flex items-center gap-3">
                      {p.cover_photo ? (
                        <img src={p.cover_photo} alt="" className="size-11 shrink-0 rounded-lg object-cover" />
                      ) : (
                        <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand text-brand-foreground">
                          <Building2 aria-hidden="true" className="size-5" />
                        </span>
                      )}
                      <div className="min-w-0">
                        <Link
                          to={`/nemovitosti/${p.id}`}
                          className="font-semibold hover:underline"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {p.name}
                        </Link>
                        <p className="text-sm text-muted-foreground">{p.address || 'Bez adresy'}</p>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">{propertyKindLabel(p.kind)}</TableCell>
                  <TableCell>
                    <OccupancyBadge occupancy={p.occupancy} />
                  </TableCell>
                  <TableCell className="hidden whitespace-normal lg:table-cell" onClick={(e) => e.stopPropagation()}>
                    {p.current_lease ? (
                      <TenantLink tenant={p.current_lease.tenant} names={p.current_lease.tenant_names} />
                    ) : p.upcoming_lease ? (
                      <>
                        <TenantLink tenant={p.upcoming_lease.tenant} names={p.upcoming_lease.tenant_names} />
                        <span className="text-muted-foreground"> od {formatDate(p.upcoming_lease.start_date)}</span>
                      </>
                    ) : p.occupancy === 'vacant' && p.asking_rent !== null ? (
                      <span className="text-muted-foreground">Nabízeno za {formatCzk(p.asking_rent)}</span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="pr-4 text-right" onClick={(e) => e.stopPropagation()}>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={`Akce pro ${p.name}`}>
                          <MoreHorizontal aria-hidden="true" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => setEditing(p)}>
                          <Pencil aria-hidden="true" />
                          Upravit
                        </DropdownMenuItem>
                        <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(p)}>
                          <Trash2 aria-hidden="true" />
                          Smazat
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <PropertyDialog
        open={editing !== null}
        property={editing === 'new' ? null : editing}
        url={base}
        onClose={() => setEditing(null)}
        onDone={done}
      />
      <DeletePropertyDialog property={deleting} url={base} onClose={() => setDeleting(null)} onDone={done} />
    </div>
  )
}

/** Create (property = null) or edit the basic data of a property. */
export function PropertyDialog({
  open,
  property,
  url,
  onClose,
  onDone,
}: {
  open: boolean
  property: Property | null
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const payload = {
      name: String(form.get('name')).trim(),
      address: String(form.get('address')).trim(),
      kind: form.get('kind'),
      status: form.get('status') ?? 'active',
    }
    run(async () => {
      if (property) {
        const p = await api<Property>(`${url}${property.id}/`, { method: 'PATCH', json: payload })
        return `Nemovitost ${p.name} je uložená.`
      }
      const p = await api<Property>(url, { method: 'POST', json: payload })
      return `Nemovitost ${p.name} je založená.`
    })
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        {/* key: a fresh form (default values) for each property. */}
        <form key={property?.id ?? 'new'} onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{property ? 'Upravit nemovitost' : 'Nová nemovitost'}</DialogTitle>
            <DialogDescription>
              Byt, dům, garáž nebo stání. Parametry pro inzerát a fotky doplníte v detailu.
            </DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field
            label="Název"
            name="name"
            id="property-name"
            placeholder="např. Byt 2B"
            defaultValue={property?.name}
            error={errors.name}
          />
          <Field
            label="Adresa"
            name="address"
            id="property-address"
            autoComplete="street-address"
            placeholder="Ulice a číslo, město"
            defaultValue={property?.address}
            error={errors.address}
          />
          <SelectField
            label="Typ"
            name="kind"
            id="property-kind"
            defaultValue={property?.kind ?? 'flat'}
            error={errors.kind}
          >
            {PROPERTY_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          {property && (
            <SelectField
              label="Stav"
              name="status"
              id="property-status"
              defaultValue={property.status}
              error={errors.status}
            >
              <option value="active">Pronajímám</option>
              <option value="inactive">Mimo provoz</option>
            </SelectField>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Ukládám…' : property ? 'Uložit' : 'Založit nemovitost'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function DeletePropertyDialog({
  property,
  url,
  onClose,
  onDone,
}: {
  property: Property | null
  url: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove() {
    if (!property) return
    setBusy(true)
    setError('')
    try {
      await api(`${url}${property.id}/`, { method: 'DELETE' })
      onDone(`Nemovitost ${property.name} je smazaná.`)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Nemovitost se nepodařilo smazat.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={property !== null}
      onOpenChange={(o) => {
        if (!o) {
          setError('')
          onClose()
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Smazat nemovitost {property?.name}?</DialogTitle>
          <DialogDescription>
            Smaže se i se všemi fotkami a nepůjde obnovit. Nemovitost se smlouvou smazat nelze, patří k ní historie
            nájmů.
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
            Smazat nemovitost
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

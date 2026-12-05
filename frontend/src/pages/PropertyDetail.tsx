import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Field, Notice, PageHeader, Panel, SelectField } from '../components/app-ui'
import { OccupancyBadge, TenantLinks, UNIT_KINDS, unitKindLabel } from '../components/domain'
import { useBreadcrumbs } from '../components/Layout'
import { api } from '../lib/api'
import { formatDate } from '../lib/format'
import type { Property, Unit } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

export function PropertyDetail() {
  const { organization } = useSession()
  const { propertyId } = useParams()
  const navigate = useNavigate()
  const org = `/api/orgs/${organization?.id}/`
  const property = useApi<Property>(
    organization ? `${org}properties/${propertyId}/` : null,
    'Nemovitost neexistuje nebo k ní nemáte přístup.',
  )
  const units = useApi<Unit[]>(organization ? `${org}units/?property=${propertyId}` : null)
  const [creating, setCreating] = useState(false)
  const [message, setMessage] = useState('')
  useBreadcrumbs([{ label: 'Nemovitosti', to: '/nemovitosti' }, { label: property.data?.name ?? 'Nemovitost' }])

  const error = property.error || units.error
  if (error) return <Notice tone="danger">{error}</Notice>
  if (!property.data || !units.data) return <Skeleton className="h-40 w-full" />
  const p = property.data

  return (
    <div className="space-y-6">
      <PageHeader
        title={p.name}
        description={p.address || 'Bez adresy'}
        actions={
          <Button className="h-10 px-4 hover:bg-primary-hover" onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            Přidat jednotku
          </Button>
        }
      />
      {message && <Notice tone="success">{message}</Notice>}
      {units.data.length === 0 ? (
        <Panel>Nemovitost zatím nemá žádné jednotky.</Panel>
      ) : (
        <div className="overflow-hidden rounded-xl bg-card shadow-xs ring-1 ring-border">
          <Table>
            <TableHeader className="bg-muted/60">
              <TableRow>
                <TableHead className="pl-4">Jednotka</TableHead>
                <TableHead>Stav</TableHead>
                <TableHead>Nájemník</TableHead>
                <TableHead className="hidden pr-4 md:table-cell">Nájem od</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {units.data.map((u) => (
                <TableRow key={u.id} className="cursor-pointer" onClick={() => navigate(`/jednotky/${u.id}`)}>
                  <TableCell className="py-3 pl-4">
                    <Link
                      to={`/jednotky/${u.id}`}
                      className="font-semibold hover:underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {u.label}
                    </Link>
                    <p className="text-sm text-muted-foreground">{unitKindLabel(u.kind)}</p>
                  </TableCell>
                  <TableCell>
                    <OccupancyBadge occupancy={u.occupancy} />
                  </TableCell>
                  <TableCell className="whitespace-normal" onClick={(e) => e.stopPropagation()}>
                    {u.current_lease ? (
                      <TenantLinks tenants={u.current_lease.tenants} />
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="hidden pr-4 tabular md:table-cell">
                    {u.current_lease ? formatDate(u.current_lease.start_date) : '—'}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      <NewUnitDialog
        open={creating}
        url={`${org}units/`}
        propertyId={p.id}
        onClose={() => setCreating(false)}
        onDone={(text) => {
          setCreating(false)
          setMessage(text)
          void units.reload()
          void property.reload()
        }}
      />
    </div>
  )
}

function NewUnitDialog({
  open,
  url,
  propertyId,
  onClose,
  onDone,
}: {
  open: boolean
  url: string
  propertyId: number
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { busy, error, errors, run } = useSubmit(onDone)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    run(async () => {
      const u = await api<Unit>(url, {
        method: 'POST',
        json: { property: propertyId, label: String(form.get('label')).trim(), kind: form.get('kind') },
      })
      return `Jednotka ${u.label} je přidaná.`
    })
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <form onSubmit={submit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Nová jednotka</DialogTitle>
            <DialogDescription>Byt, garáž, parkovací stání nebo nebytový prostor.</DialogDescription>
          </DialogHeader>
          {error && <Notice tone="danger">{error}</Notice>}
          <Field
            label="Označení jednotky"
            name="label"
            id="unit-label"
            placeholder="např. Byt 2B"
            error={errors.label}
          />
          <SelectField label="Typ jednotky" name="kind" id="unit-kind" defaultValue="flat" error={errors.kind}>
            {UNIT_KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          <DialogFooter>
            <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
              Zrušit
            </Button>
            <Button type="submit" className="h-10 px-4" disabled={busy}>
              {busy ? 'Ukládám…' : 'Přidat jednotku'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

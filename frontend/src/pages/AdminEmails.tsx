/*
 * Administrace → E-maily (#93): every e-mail the app sent or failed to send, across
 * organizations and without one (password links). Read only; the content is not stored.
 */
import { useEffect, useState } from 'react'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, SelectField, ToneBadge } from '../components/app-ui'
import { formatDateTime } from '../lib/format'
import type { AdminEmails, AdminOrganization } from '../lib/types'
import { useApi } from '../lib/useApi'

export function AdminEmailsPage() {
  const [failed, setFailed] = useState(false)
  const [organization, setOrganization] = useState('')
  const [kind, setKind] = useState('')
  const [query, setQuery] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => setQ(query.trim()), 300)
    return () => clearTimeout(timer)
  }, [query])

  const params = new URLSearchParams()
  if (failed) params.set('failed', '1')
  if (organization) params.set('organization', organization)
  if (kind) params.set('kind', kind)
  if (q) params.set('q', q)
  const { data, error } = useApi<AdminEmails>(`/api/admin/emails/?${params}`)
  const orgs = useApi<AdminOrganization[]>('/api/admin/organizations/')

  return (
    <div className="space-y-4">
      {data && (
        <Notice tone={data.failed_week ? 'danger' : 'success'}>
          {data.failed_week
            ? `Za posledních 7 dní se nepodařilo odeslat ${data.failed_week} ${data.failed_week === 1 ? 'e-mail' : data.failed_week < 5 ? 'e-maily' : 'e-mailů'}.`
            : 'Za posledních 7 dní odešly všechny e-maily.'}
        </Notice>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid min-w-56 flex-1 gap-1.5">
          <Label htmlFor="email-search">Hledat v příjemcích a předmětu</Label>
          <Input
            id="email-search"
            type="search"
            className="h-10 bg-card"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <SelectField
          label="Organizace"
          id="email-organization"
          value={organization}
          onChange={(e) => setOrganization(e.target.value)}
        >
          <option value="">Všechny</option>
          <option value="none">Bez organizace</option>
          {orgs.data?.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </SelectField>
        <SelectField label="Druh" id="email-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Všechny</option>
          {data?.kinds.map((k) => (
            <option key={k.value} value={k.value}>
              {k.label}
            </option>
          ))}
        </SelectField>
        <div className="flex min-h-10 items-center gap-2">
          <Checkbox id="email-failed" checked={failed} onCheckedChange={(v) => setFailed(v === true)} />
          <Label htmlFor="email-failed" className="text-base font-normal">
            Jen neodeslané
          </Label>
        </div>
      </div>
      {!data ? (
        error ? (
          <Notice tone="danger">{error}</Notice>
        ) : (
          <Skeleton className="h-32" />
        )
      ) : data.results.length === 0 ? (
        <p className="text-muted-foreground">Žádný e-mail neodpovídá.</p>
      ) : (
        <div>
          <Table aria-label="E-maily" scrollLabel="Tabulka e-mailů">
            <TableHeader>
              <TableRow>
                <TableHead>Kdy</TableHead>
                <TableHead>Organizace</TableHead>
                <TableHead>Druh</TableHead>
                <TableHead>Příjemci</TableHead>
                <TableHead>Předmět</TableHead>
                <TableHead>Stav</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.results.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="tabular">{formatDateTime(e.created_at)}</TableCell>
                  <TableCell className="whitespace-normal">
                    {e.organization?.name ?? <span className="text-muted-foreground">bez organizace</span>}
                  </TableCell>
                  <TableCell className="whitespace-normal">{e.kind_label || '—'}</TableCell>
                  <TableCell className="whitespace-normal [overflow-wrap:anywhere]">{e.recipients}</TableCell>
                  <TableCell className="whitespace-normal">{e.subject}</TableCell>
                  <TableCell className="whitespace-normal">
                    <ToneBadge tone={e.status === 'failed' ? 'danger' : 'success'}>{e.status_label}</ToneBadge>
                    {e.error && <span className="mt-1 block text-sm text-danger-fg">{e.error}</span>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {data.results.length === 200 && (
            <p className="mt-2 text-sm text-muted-foreground">Zobrazeno posledních 200, upřesněte filtr.</p>
          )}
        </div>
      )}
    </div>
  )
}

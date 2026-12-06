/*
 * Administrace → Avíza (#94): whether bank notices keep arriving and getting processed per
 * organization, and the notices the app refused, with their source and a second attempt.
 * The source holds personal and bank data: shown as plain text, and every view is audited.
 */
import { useState } from 'react'
import { FileText, RotateCcw } from 'lucide-react'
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
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, Button, Notice, ToneBadge } from '../components/app-ui'
import { ApiError, api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { AdminBank, AdminRejectedNotice } from '../lib/types'
import { useApi } from '../lib/useApi'

const when = (iso: string | null) => (iso ? formatDateTime(iso) : '—')

export function AdminBankPage() {
  const [resolved, setResolved] = useState(false)
  const { data, error, reload } = useApi<AdminBank>(`/api/admin/bank/${resolved ? '?resolved=1' : ''}`)
  const [message, setMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState('')
  const [viewing, setViewing] = useState<AdminRejectedNotice | null>(null)

  async function reprocess(n: AdminRejectedNotice) {
    setBusy(n.id)
    setMessage('')
    setActionError('')
    try {
      const result = await api<{ processed: boolean; notice: AdminRejectedNotice }>(
        `/api/admin/bank/${n.id}/reprocess/`,
        { method: 'POST' },
      )
      if (result.processed) setMessage('Avízo je zpracované.')
      else setActionError(`Avízo se znovu nepodařilo zpracovat: ${result.notice.reason}`)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : 'Zpracování se nepodařilo.')
    } finally {
      setBusy('')
      void reload()
    }
  }

  if (!data) return error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />

  return (
    <div className="space-y-8">
      {message && <Notice tone="success">{message}</Notice>}
      {actionError && <Notice tone="danger">{actionError}</Notice>}

      <section aria-labelledby="bank-orgs" className="space-y-3">
        <div>
          <h2 id="bank-orgs" className="font-display text-xl font-bold">
            Organizace
          </h2>
          <p className="text-sm text-muted-foreground">
            Poslední přijaté avízo a co se za posledních 30 dní nezpracovalo samo. Odmítnutých bez organizace (neznámá
            adresa): {data.unassigned}.
          </p>
        </div>
        <Table aria-label="Avíza podle organizací" scrollLabel="Tabulka avíz podle organizací">
          <TableHeader>
            <TableRow>
              <TableHead>Organizace</TableHead>
              <TableHead>Poslední avízo</TableHead>
              <TableHead className="text-right">Ke kontrole</TableHead>
              <TableHead className="text-right">Neověřený podpis</TableHead>
              <TableHead className="text-right">Odmítnutá</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.organizations.map((o) => (
              <TableRow key={o.id}>
                <TableCell className="font-semibold whitespace-normal">
                  {o.name}
                  {o.suspended && (
                    <ToneBadge tone="danger" className="ml-2">
                      Pozastavená
                    </ToneBadge>
                  )}
                </TableCell>
                <TableCell className="tabular whitespace-normal">
                  {o.last_notice ? when(o.last_notice) : <span className="text-muted-foreground">zatím žádné</span>}
                  {o.stale && (
                    <ToneBadge tone="warning" className="ml-2">
                      Déle nic
                    </ToneBadge>
                  )}
                </TableCell>
                <TableCell className="text-right tabular">{o.review}</TableCell>
                <TableCell className="text-right tabular">{o.unverified}</TableCell>
                <TableCell className={`text-right tabular ${o.rejected ? 'font-semibold text-danger-fg' : ''}`}>
                  {o.rejected}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>

      <section aria-labelledby="bank-rejected" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="bank-rejected" className="font-display text-xl font-bold">
              Odmítnutá avíza
            </h2>
            <p className="text-sm text-muted-foreground">
              E-maily, které aplikace nezpracovala. Zpracovat znovu je bezpečné, stejné avízo se nezapíše dvakrát.
            </p>
          </div>
          <div className="flex min-h-10 items-center gap-2">
            <Checkbox id="bank-resolved" checked={resolved} onCheckedChange={(v) => setResolved(v === true)} />
            <Label htmlFor="bank-resolved" className="text-base font-normal">
              Zobrazit vyřízená
            </Label>
          </div>
        </div>
        {data.rejected.length === 0 ? (
          <p className="text-muted-foreground">
            {resolved ? 'Žádné vyřízené avízo.' : 'Žádné odmítnuté avízo nečeká.'}
          </p>
        ) : (
          <Table aria-label="Odmítnutá avíza" scrollLabel="Tabulka odmítnutých avíz">
            <TableHeader>
              <TableRow>
                <TableHead>Přijato</TableHead>
                <TableHead>Organizace</TableHead>
                <TableHead>Předmět</TableHead>
                <TableHead>Důvod</TableHead>
                <TableHead>
                  <span className="sr-only">Akce</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.rejected.map((n) => (
                <TableRow key={n.id}>
                  <TableCell className="tabular whitespace-normal">
                    {when(n.created_at)}
                    <span className="block text-sm text-muted-foreground">{n.source_label}</span>
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {n.organization?.name ?? <span className="text-muted-foreground">neznámá adresa</span>}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {n.subject || <span className="text-muted-foreground">bez předmětu</span>}
                    {n.sender && <span className="block text-sm text-muted-foreground">{n.sender}</span>}
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    {n.resolved_at ? (
                      <>
                        <ToneBadge tone="success">Vyřízeno {when(n.resolved_at)}</ToneBadge>
                        {n.transaction && (
                          <span className="mt-1 block text-sm">
                            <Amount value={n.transaction.amount} /> · {n.transaction.status_label}
                          </span>
                        )}
                      </>
                    ) : (
                      n.reason
                    )}
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap justify-end gap-2">
                      <Button variant="secondary" size="sm" onClick={() => setViewing(n)}>
                        <FileText aria-hidden="true" />
                        Zdroj
                      </Button>
                      {!n.resolved_at && (
                        <Button size="sm" disabled={busy === n.id} onClick={() => void reprocess(n)}>
                          <RotateCcw aria-hidden="true" />
                          Zpracovat znovu
                        </Button>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>
      <SourceDialog notice={viewing} onClose={() => setViewing(null)} />
    </div>
  )
}

/** Asks first (personal and bank data), then loads the source; the server audits the view. */
function SourceDialog({ notice, onClose }: { notice: AdminRejectedNotice | null; onClose: () => void }) {
  const [raw, setRaw] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function show() {
    if (!notice) return
    setBusy(true)
    setError('')
    try {
      setRaw((await api<{ raw: string }>(`/api/admin/bank/${notice.id}/source/`)).raw)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Zdroj se nepodařilo načíst.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      open={notice !== null}
      onOpenChange={(open) => {
        if (!open) {
          setRaw(null)
          setError('')
          onClose()
        }
      }}
    >
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Zdroj avíza</DialogTitle>
          <DialogDescription>
            Původní e-mail může obsahovat osobní a bankovní údaje. Zobrazení se zapíše do auditu.
          </DialogDescription>
        </DialogHeader>
        {error && <Notice tone="danger">{error}</Notice>}
        {raw === null ? (
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="secondary">Zavřít</Button>
            </DialogClose>
            <Button disabled={busy} onClick={() => void show()}>
              Zobrazit zdroj
            </Button>
          </DialogFooter>
        ) : (
          <pre
            tabIndex={0}
            aria-label="Původní e-mail"
            className="max-h-[60vh] overflow-auto rounded-md bg-muted p-3 text-xs whitespace-pre-wrap [overflow-wrap:anywhere]"
          >
            {raw}
          </pre>
        )}
      </DialogContent>
    </Dialog>
  )
}

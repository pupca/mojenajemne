/*
 * Administrace → Systém (#95): the deployed version and whether the scheduled tasks run.
 * A task fails when its last run raised, and does not run when its last success is older
 * than three of its intervals (or it never succeeded).
 */
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Notice, Panel, ToneBadge } from '../components/app-ui'
import { formatDateTime } from '../lib/format'
import type { AdminSystem, AdminTaskState } from '../lib/types'
import { useApi } from '../lib/useApi'

const STATE: Record<AdminTaskState, { label: string; tone: 'success' | 'danger' | 'warning' }> = {
  ok: { label: 'V pořádku', tone: 'success' },
  failing: { label: 'Selhává', tone: 'danger' },
  stale: { label: 'Neběží', tone: 'danger' },
  never: { label: 'Zatím neproběhla', tone: 'warning' },
}

const when = (iso: string | null) => (iso ? formatDateTime(iso) : '—')

function every(seconds: number) {
  if (seconds % 86400 === 0) return 'denně'
  if (seconds % 3600 === 0) return seconds === 3600 ? 'každou hodinu' : `každých ${seconds / 3600} h`
  if (seconds % 60 === 0) return seconds === 60 ? 'každou minutu' : `každých ${seconds / 60} min`
  return `každých ${seconds} s`
}

export function AdminSystemPage() {
  const { data, error } = useApi<AdminSystem>('/api/admin/system/')
  if (!data) return error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />
  const broken = data.tasks.filter((t) => t.state === 'failing' || t.state === 'stale')

  return (
    <div className="space-y-6">
      <Panel aria-labelledby="version-heading" className="space-y-1">
        <h2 id="version-heading" className="font-display text-xl font-bold">
          Nasazená verze
        </h2>
        {data.version ? (
          <p>
            Commit{' '}
            <a
              href={data.commit_url}
              target="_blank"
              rel="noreferrer"
              className="font-mono font-medium text-primary underline-offset-4 hover:underline"
            >
              {data.version.slice(0, 12)}
            </a>
          </p>
        ) : (
          <p className="text-muted-foreground">Vývojová verze (bez nasazeného commitu).</p>
        )}
      </Panel>

      <section aria-labelledby="tasks-heading" className="space-y-3">
        <h2 id="tasks-heading" className="font-display text-xl font-bold">
          Plánované úlohy
        </h2>
        {broken.length > 0 ? (
          <Notice tone="danger">
            Pozor: {broken.map((t) => `${t.label} (${STATE[t.state].label.toLowerCase()})`).join(', ')}.
          </Notice>
        ) : (
          <Notice tone="success">Všechny úlohy, které už běžely, běží včas.</Notice>
        )}
        <Table aria-label="Plánované úlohy" scrollLabel="Tabulka plánovaných úloh">
          <TableHeader>
            <TableRow>
              <TableHead>Úloha</TableHead>
              <TableHead>Stav</TableHead>
              <TableHead>Poslední běh</TableHead>
              <TableHead>Poslední úspěch</TableHead>
              <TableHead>Výsledek</TableHead>
              <TableHead>Poslední chyba</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.tasks.map((t) => (
              <TableRow key={t.key}>
                <TableCell className="whitespace-normal">
                  <span className="block font-semibold">{t.label}</span>
                  <span className="block text-sm text-muted-foreground">{every(t.interval)}</span>
                </TableCell>
                <TableCell>
                  <ToneBadge tone={STATE[t.state].tone}>{STATE[t.state].label}</ToneBadge>
                  {t.failures > 1 && <span className="block text-sm text-danger-fg">{t.failures}× za sebou</span>}
                </TableCell>
                <TableCell className="tabular">{when(t.last_started_at)}</TableCell>
                <TableCell className="tabular">{when(t.last_success_at)}</TableCell>
                <TableCell className="whitespace-normal">{t.last_result || '—'}</TableCell>
                <TableCell className="whitespace-normal">
                  {t.last_error ? (
                    <>
                      <span className="block tabular">{when(t.last_error_at)}</span>
                      <span className="block text-sm text-danger-fg [overflow-wrap:anywhere]">{t.last_error}</span>
                    </>
                  ) : (
                    '—'
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>
    </div>
  )
}

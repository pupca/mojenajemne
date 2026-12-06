/* Platby (#103): one history by month, the charges and the payments received in each. */
import { useEffect, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { Amount, Panel, StatusBadge } from '../../components/app-ui'
import { formatDate, formatMonth } from '../../lib/format'
import type { PortalHistoryRow, PortalPage } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { Pager } from './parts'
import { usePortalLease } from './PortalLease'

export function PortalPaymentsPage() {
  const { lease, base, version } = usePortalLease()
  const [page, setPage] = useState(1)
  const { data } = useApi<PortalPage<PortalHistoryRow>>(`${base}history/?page=${page}&v=${version}`)
  useEffect(() => {
    document.title = `Platby · ${lease.property_name} · Portál nájemníka`
  }, [lease])

  return (
    <Panel aria-labelledby="history-heading" className="p-0 sm:p-0">
      <div className="px-4 pt-4">
        <h2 id="history-heading" className="font-display text-lg font-bold">
          Platby po měsících
        </h2>
        <p className="text-sm text-muted-foreground">
          Platba je u měsíce, na který jste platili. Rozbalte měsíc pro podrobnosti.
        </p>
      </div>
      {data?.count === 0 && <p className="p-4 text-muted-foreground">Zatím žádné předpisy ani platby.</p>}
      {data && data.count > 0 && (
        <>
          <ul className="mt-2 divide-y border-t" aria-label="Měsíce">
            {data.results.map((month) => (
              <li key={month.period}>
                <details className="group">
                  <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 px-4 py-3 hover:bg-muted/60 [&::-webkit-details-marker]:hidden">
                    <span>
                      <span className="font-medium capitalize">{formatMonth(month.period)}</span>
                      <span className="block text-sm text-muted-foreground tabular">
                        {month.charged > 0 ? (
                          <>
                            Předepsáno <Amount value={month.charged} /> · zaplaceno <Amount value={month.paid} />
                          </>
                        ) : (
                          'Bez předpisu'
                        )}
                      </span>
                    </span>
                    <span className="flex items-center gap-2">
                      {month.status && <StatusBadge status={month.status} />}
                      <ChevronDown
                        aria-hidden="true"
                        className="size-4 text-muted-foreground transition-transform group-open:rotate-180"
                      />
                    </span>
                  </summary>
                  <div className="space-y-3 bg-muted/30 px-4 py-3 text-sm">
                    {month.items.length > 0 && (
                      <div>
                        <h3 className="font-semibold">
                          Předpisy{month.due_date && ` · splatnost ${formatDate(month.due_date)}`}
                        </h3>
                        <ul className="mt-1 space-y-1">
                          {month.items.map((item) => (
                            <li key={item.id} className="flex justify-between gap-2 tabular">
                              <span>{item.label}</span>
                              <Amount value={item.amount} />
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <div>
                      <h3 className="font-semibold">Přijaté platby</h3>
                      {month.payments.length === 0 ? (
                        <p className="text-muted-foreground">Žádné.</p>
                      ) : (
                        <ul className="mt-1 space-y-1">
                          {month.payments.map((p) => (
                            <li key={`${p.id}-${p.amount}`} className="flex justify-between gap-2 tabular">
                              <span>
                                {formatDate(p.received_on)}
                                {p.amount !== p.total && (
                                  <span className="text-muted-foreground">
                                    {' '}
                                    · část platby <Amount value={p.total} />
                                  </span>
                                )}
                              </span>
                              <Amount value={p.amount} />
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                </details>
              </li>
            ))}
          </ul>
          <Pager label="Měsíce" data={data} onPage={setPage} />
        </>
      )}
    </Panel>
  )
}

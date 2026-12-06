/* Dokumenty (#103): what waits for a signature first, then everything published. */
import { useEffect, useState } from 'react'
import { Download, FileCheck, FileText, PenLine } from 'lucide-react'
import { Button, Panel, ToneBadge } from '../../components/app-ui'
import { fileSize } from '../../lib/documents'
import { formatDate } from '../../lib/format'
import type { PortalDocuments } from '../../lib/types'
import { useApi } from '../../lib/useApi'
import { ActionCard, Pager, documentBadge } from './parts'
import { usePortalLease } from './PortalLease'

export function PortalDocumentsPage() {
  const { lease, base, toSign, sign, version } = usePortalLease()
  const [page, setPage] = useState(1)
  const { data: documents } = useApi<PortalDocuments>(`${base}documents/?page=${page}&v=${version}`)
  useEffect(() => {
    document.title = `Dokumenty · ${lease.property_name} · Portál nájemníka`
  }, [lease])

  return (
    <>
      {toSign.length > 0 && (
        <ActionCard id="to-sign-heading" title="Čeká na váš podpis">
          <ul className="space-y-2">
            {toSign.map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{doc.title}</span>
                <Button onClick={() => sign(doc)}>
                  <PenLine aria-hidden="true" />
                  Přečíst a podepsat
                </Button>
              </li>
            ))}
          </ul>
        </ActionCard>
      )}
      <Panel aria-labelledby="documents-heading" className="p-0 sm:p-0">
        <h2 id="documents-heading" className="px-4 pt-4 font-display text-lg font-bold">
          Dokumenty
        </h2>
        {documents?.count === 0 && <p className="p-4 text-muted-foreground">Zatím žádné dokumenty.</p>}
        <ul className="divide-y" aria-label="Dokumenty">
          {documents?.results.map((doc) => {
            const badge = documentBadge(doc)
            const signed = doc.signature?.status === 'completed' && doc.signature.method === 'in_app'
            return (
              <li key={doc.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <FileText aria-hidden="true" className="size-5 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium [overflow-wrap:anywhere]">{doc.title}</span>
                  <span className="text-sm text-muted-foreground">
                    {doc.kind_label} · {formatDate(doc.created_at.slice(0, 10))} · {fileSize(doc.size)}
                  </span>
                  {badge && (
                    <span className="mt-1 block">
                      <ToneBadge tone={badge.tone}>{badge.label}</ToneBadge>
                    </span>
                  )}
                </span>
                {doc.signature?.my_status === 'pending' && doc.signature.status === 'pending' ? (
                  <Button onClick={() => sign(doc)}>Podepsat</Button>
                ) : (
                  <Button asChild variant="secondary" size="default" className="min-h-10">
                    <a href={doc.url} aria-label={`Stáhnout ${doc.title}`}>
                      {signed ? <FileCheck aria-hidden="true" /> : <Download aria-hidden="true" />}
                      {signed ? 'Podepsané PDF' : 'Stáhnout'}
                    </a>
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
        {documents && <Pager label="Dokumenty" data={documents} onPage={setPage} />}
      </Panel>
    </>
  )
}

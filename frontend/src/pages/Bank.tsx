import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { Check, Copy, ShieldAlert, Sparkles, Upload } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Amount, Notice, PageHeader, Panel, ToneBadge } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { ApiError, api, fieldErrors } from '../lib/api'
import { formatDate } from '../lib/format'
import type { BankTransaction, Lease } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSession } from '../session'

type Inbound = { address: string; accounts: string[] }

/** "Platby a banka": the notice address, payments waiting for the manager and handled ones. */
export function Bank() {
  const { organization } = useSession()
  const base = `/api/orgs/${organization?.id}/bank/`
  const open = useApi<BankTransaction[]>(organization ? `${base}transactions/?open=1` : null)
  const handled = useApi<BankTransaction[]>(organization ? `${base}transactions/` : null)
  const leases = useApi<Lease[]>(organization ? `/api/orgs/${organization.id}/leases/` : null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [ignoringAll, setIgnoringAll] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  useBreadcrumbs([{ label: 'Platby a banka' }])

  async function run(request: () => Promise<string>) {
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const done = await request()
      await Promise.all([open.reload(), handled.reload()])
      // Announce the result once the lists show it and the buttons are enabled again.
      setMessage(done)
    } catch (e) {
      setError(Object.values(fieldErrors(e))[0] ?? (e instanceof ApiError ? e.message : 'Akce se nepodařila.'))
    } finally {
      setBusy(false)
    }
  }

  function upload(files: FileList | null) {
    const file = files?.[0]
    if (!file) return
    const body = new FormData()
    body.append('file', file)
    void run(async () => {
      const tx = await api<BankTransaction & { created: boolean }>(`${base}transactions/upload/`, {
        method: 'POST',
        body,
      })
      if (fileInput.current) fileInput.current.value = ''
      return tx.created
        ? `Avízo je načtené: ${tx.counter_name || 'platba'} ${formatAmount(tx)}.`
        : 'Toto avízo už bylo načtené dřív, nic nového nevzniklo.'
    })
  }

  const post = (tx: BankTransaction, action: string, json?: object) =>
    api<BankTransaction>(`${base}transactions/${tx.id}/${action}/`, { method: 'POST', json: json ?? {} })

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platby a banka"
        description="Platby z avíz banky. Jasné platby se připíšou ke smlouvě samy, ostatní čekají na vaši kontrolu."
        actions={
          <>
            <input
              ref={fileInput}
              id="notice-upload"
              aria-label="Nahrát avízo (.eml)"
              tabIndex={-1}
              type="file"
              accept=".eml,message/rfc822"
              className="sr-only"
              onChange={(e) => upload(e.target.files)}
            />
            <Button variant="outline" className="h-10 px-4" disabled={busy} onClick={() => fileInput.current?.click()}>
              <Upload aria-hidden="true" />
              Nahrát avízo (.eml)
            </Button>
          </>
        }
      />
      {message && <Notice tone="success">{message}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}

      <InboundPanel url={`${base}inbound/`} owner={organization?.role === 'owner'} />

      <Panel aria-labelledby="bank-open-heading">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="bank-open-heading" className="font-display text-2xl font-bold">
            Ke kontrole
          </h2>
          {(open.data?.length ?? 0) > 1 && !ignoringAll && (
            <Button variant="outline" className="h-10 px-4" disabled={busy} onClick={() => setIgnoringAll(true)}>
              Označit vše jako nesouvisející
            </Button>
          )}
        </div>
        {ignoringAll && open.data && (
          <div className="mt-3 space-y-2">
            <p className="rounded-md bg-warning-bg p-3 text-sm text-warning-fg">
              Všechny platby ve frontě ({open.data.length}) označíme jako nesouvisející s nájmem. Každou jde později ve
              Vyřízených vrátit ke kontrole.
            </p>
            <div className="flex gap-2">
              <Button
                disabled={busy}
                onClick={() => {
                  const ids = open.data?.map((tx) => tx.id) ?? []
                  setIgnoringAll(false)
                  void run(async () => {
                    const { ignored } = await api<{ ignored: number }>(`${base}transactions/ignore_all/`, {
                      method: 'POST',
                      json: { ids },
                    })
                    return `${ignored} ${plural(ignored, 'platba je označená', 'platby jsou označené', 'plateb je označených')} jako nesouvisející s nájmem.`
                  })
                }}
              >
                Označit vše
              </Button>
              <Button variant="outline" disabled={busy} onClick={() => setIgnoringAll(false)}>
                Zpět
              </Button>
            </div>
          </div>
        )}
        {open.error && <Notice tone="danger">{open.error}</Notice>}
        {!open.data && !open.error && <Skeleton className="mt-4 h-24 w-full" />}
        {open.data?.length === 0 && <p className="mt-2 text-muted-foreground">Všechny platby jsou vyřízené.</p>}
        <ul className="mt-4 space-y-4">
          {open.data?.map((tx) => (
            <OpenItem
              key={tx.id}
              tx={tx}
              leases={leases.data ?? []}
              busy={busy}
              onConfirm={(lease) =>
                run(async () => {
                  const done = await post(tx, 'confirm', lease ? { lease } : {})
                  return `Platba ${formatAmount(tx)} je zapsaná ke smlouvě ${done.lease?.label}.`
                })
              }
              onDeposit={(lease) =>
                run(async () => {
                  const done = await post(tx, 'deposit', lease ? { lease } : {})
                  return `Platba ${formatAmount(tx)} je zapsaná jako jistota ke smlouvě ${done.lease?.label}.`
                })
              }
              onIgnore={() =>
                run(async () => {
                  await post(tx, 'ignore')
                  return `Platba ${formatAmount(tx)} je označená jako nesouvisející s nájmem.`
                })
              }
            />
          ))}
        </ul>
      </Panel>

      <Panel aria-labelledby="bank-done-heading">
        <h2 id="bank-done-heading" className="font-display text-2xl font-bold">
          Vyřízené
        </h2>
        {handled.data?.length === 0 && <p className="mt-2 text-muted-foreground">Zatím nic.</p>}
        <ul className="mt-2 divide-y divide-border">
          {handled.data?.map((tx) => (
            <li key={tx.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3">
              <span className="min-w-0">
                <span className="font-medium">{tx.counter_name || tx.counter_account || 'Platba'}</span>
                <span className="block text-sm text-muted-foreground">
                  {formatDate(tx.booked_on)}
                  {tx.variable_symbol && ` · VS ${tx.variable_symbol}`} ·{' '}
                  {tx.lease ? (
                    <>
                      {tx.as_deposit && 'Jistota · '}
                      <Link to={`/smlouvy/${tx.lease.id}`} className="hover:underline">
                        {tx.lease.label}
                      </Link>
                    </>
                  ) : (
                    tx.status_label
                  )}
                </span>
                {tx.auto && (
                  <span className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                    <ToneBadge tone="info">
                      <Sparkles aria-hidden="true" />
                      Připsáno automaticky
                    </ToneBadge>
                    {tx.reason}
                  </span>
                )}
              </span>
              <span className="flex items-center gap-3">
                {tx.status === 'matched' && (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    aria-label={`Zrušit přiřazení platby ${formatAmount(tx)} ke smlouvě ${tx.lease?.label ?? ''}`}
                    onClick={() =>
                      run(async () => {
                        await post(tx, 'unmatch')
                        return `Přiřazení platby ${formatAmount(tx)} je zrušené, platba čeká ke kontrole.`
                      })
                    }
                  >
                    Zrušit přiřazení
                  </Button>
                )}
                {tx.status === 'ignored' && (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    onClick={() =>
                      run(async () => {
                        await post(tx, 'reopen')
                        return 'Platba je zpět ke kontrole.'
                      })
                    }
                  >
                    Vrátit ke kontrole
                  </Button>
                )}
                <span className="font-semibold">{formatAmount(tx)}</span>
              </span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  )
}

function plural(n: number, one: string, few: string, many: string) {
  return n === 1 ? one : n >= 2 && n <= 4 ? few : many
}

function formatAmount(tx: BankTransaction) {
  const value = new Intl.NumberFormat('cs-CZ', { style: 'currency', currency: tx.currency }).format(tx.amount / 100)
  return tx.direction === 'out' ? `−${value}` : value
}

function OpenItem({
  tx,
  leases,
  busy,
  onConfirm,
  onDeposit,
  onIgnore,
}: {
  tx: BankTransaction
  leases: Lease[]
  busy: boolean
  onConfirm: (lease?: string) => void
  onDeposit: (lease?: string) => void
  onIgnore: () => void
}) {
  const [choice, setChoice] = useState('')
  const incoming = tx.direction === 'in' && tx.currency === 'CZK'
  const selectId = `tx-${tx.id}-lease`
  return (
    <li className="rounded-lg p-4 ring-1 ring-border">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{tx.counter_name || 'Neznámý plátce'}</p>
          <p className="text-sm text-muted-foreground">
            {formatDate(tx.booked_on)} · {tx.variable_symbol ? `VS ${tx.variable_symbol}` : 'bez VS'}
            {tx.counter_account && ` · z účtu ${tx.counter_account}`} · na účet {tx.own_account}
          </p>
        </div>
        <span className="flex items-center gap-2">
          {!tx.verified && (
            <ToneBadge tone="danger">
              <ShieldAlert aria-hidden="true" />
              Neověřené
            </ToneBadge>
          )}
          <span className="font-display text-xl font-bold">
            {tx.currency === 'CZK' && tx.direction === 'in' ? <Amount value={tx.amount} /> : formatAmount(tx)}
          </span>
        </span>
      </div>
      <div
        className={`mt-3 flex gap-2 rounded-md p-3 text-sm ${tx.status === 'proposed' ? 'bg-info-bg text-info-fg' : 'bg-warning-bg text-warning-fg'}`}
      >
        <Sparkles aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <p>{tx.reason}</p>
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        {incoming && tx.suggested_lease && (
          <Button className="h-10 px-4" disabled={busy} onClick={() => onConfirm()}>
            Zapsat ke smlouvě {tx.suggested_lease.label}
          </Button>
        )}
        {incoming && (
          <span className="flex flex-wrap items-end gap-2">
            <span className="flex flex-col gap-1.5">
              <label htmlFor={selectId} className="text-sm font-medium">
                {tx.suggested_lease ? 'Jiná smlouva' : 'Smlouva'}
              </label>
              <select
                id={selectId}
                value={choice}
                onChange={(e) => setChoice(e.target.value)}
                className="h-10 rounded-md border border-input bg-card px-3 text-sm"
              >
                <option value="">Vyberte smlouvu…</option>
                {leases
                  .filter((l) => l.status !== 'draft')
                  .map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.property_name} ({l.tenant_names})
                    </option>
                  ))}
              </select>
            </span>
            <Button
              variant="outline"
              className="h-10 px-4"
              disabled={busy || !choice}
              onClick={() => onConfirm(choice)}
            >
              Zapsat k vybrané
            </Button>
            <Button
              variant="outline"
              className="h-10 px-4"
              disabled={busy || !(choice || tx.suggested_lease)}
              onClick={() => onDeposit(choice || undefined)}
            >
              Zapsat jako jistotu
            </Button>
          </span>
        )}
        <Button variant="ghost" className="h-10 px-4 text-muted-foreground" disabled={busy} onClick={onIgnore}>
          Nesouvisí s nájmem
        </Button>
      </div>
    </li>
  )
}

function InboundPanel({ url, owner }: { url: string; owner: boolean }) {
  const { data, error, reload } = useApi<Inbound>(url)
  const [copied, setCopied] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [failure, setFailure] = useState('')

  async function regenerate() {
    setFailure('')
    try {
      await api(`${url}regenerate/`, { method: 'POST' })
      setConfirming(false)
      await reload()
    } catch (e) {
      setFailure(e instanceof ApiError ? e.message : 'Novou adresu se nepodařilo vytvořit.')
    }
  }

  return (
    <Panel aria-labelledby="bank-inbound-heading">
      <h2 id="bank-inbound-heading" className="font-display text-2xl font-bold">
        Adresa pro avíza
      </h2>
      {error && <Notice tone="danger">{error}</Notice>}
      {!data && !error && <Skeleton className="mt-3 h-10 w-80" />}
      {data && (
        <>
          <p className="mt-1 text-muted-foreground">
            V internetovém bankovnictví nastavte posílání upozornění o pohybech na účtu na tuto adresu. V Air Bank: Účty
            a karty › Možnosti › Info o dění na účtu.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <code className="rounded-md bg-muted px-3 py-2 font-mono text-sm break-all">{data.address}</code>
            <Button
              variant="outline"
              size="sm"
              aria-label="Kopírovat adresu pro avíza"
              onClick={() => {
                void navigator.clipboard.writeText(data.address)
                setCopied(true)
              }}
            >
              {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
              {copied ? 'Zkopírováno' : 'Kopírovat'}
            </Button>
          </div>
          <p className="mt-3 text-sm text-muted-foreground">
            {data.accounts.length
              ? `Párujeme platby na účty ze smluv: ${data.accounts.join(', ')}. Platba na jiný účet počká na kontrolu.`
              : 'Žádná smlouva zatím nemá cílový účet, všechny platby počkají na kontrolu.'}
          </p>
          {owner &&
            (confirming ? (
              <div className="mt-3 space-y-2">
                <Notice tone="danger">
                  Stará adresa přestane fungovat a novou bude potřeba nastavit v bance. Pokračovat?
                </Notice>
                {failure && <Notice tone="danger">{failure}</Notice>}
                <div className="flex gap-2">
                  <Button variant="destructive" size="sm" onClick={() => void regenerate()}>
                    Vytvořit novou adresu
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => setConfirming(false)}>
                    Ponechat
                  </Button>
                </div>
              </div>
            ) : (
              <Button variant="link" className="mt-1 h-auto px-0" onClick={() => setConfirming(true)}>
                Adresa se dostala ke třetí osobě? Vytvořit novou
              </Button>
            ))}
        </>
      )}
    </Panel>
  )
}

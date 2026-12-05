import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Download } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Logo } from '../components/Layout'
import { Button, Field, Notice, Panel, ToneBadge } from '../components/app-ui'
import { ApiError, api, fieldErrors } from '../lib/api'
import { formatDate } from '../lib/format'
import type { PublicSignature } from '../lib/types'

const SIGNER_STATUS = { pending: 'čeká na podpis', signed: 'podepsáno', declined: 'odmítnuto' } as const

/** Public page behind the personal link from the e-mail. The token in the URL is the only credential. */
export function SignDocument({ token }: { token: string }) {
  const base = `/api/sign/${encodeURIComponent(token)}/`
  const [data, setData] = useState<PublicSignature | null>(null)
  const [loadError, setLoadError] = useState('')
  const [agree, setAgree] = useState(false)
  const [codeSentTo, setCodeSentTo] = useState('')
  const [code, setCode] = useState('')
  const [declining, setDeclining] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [codeError, setCodeError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      setData(await api<PublicSignature>(base))
    } catch (e) {
      setLoadError(e instanceof ApiError ? e.message : 'Dokument se nepodařilo načíst.')
    }
  }, [base])

  useEffect(() => {
    document.title = 'Podpis dokumentu · Moje nájemné'
    void load()
  }, [load])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    setCodeError('')
    try {
      await action()
    } catch (e) {
      const fields = fieldErrors(e)
      if (e instanceof ApiError && e.status === 400 && fields.detail?.includes('Kód')) setCodeError(fields.detail)
      else setError(Object.values(fields)[0] ?? 'Akci se nepodařilo provést. Zkuste to znovu.')
    } finally {
      setBusy(false)
    }
  }

  const sendCode = () =>
    run(async () => {
      const response = await api<{ email: string }>(`${base}code/`, { method: 'POST' })
      setCodeSentTo(response.email)
    })

  const sign = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await api(`${base}sign/`, { method: 'POST', json: { code, agree } })
      await load()
    })
  }

  const decline = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await api(`${base}decline/`, { method: 'POST', json: { reason } })
      setDeclining(false)
      await load()
    })
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-4 p-4 sm:p-8">
      <Logo />
      {loadError && <Notice tone="danger">{loadError}</Notice>}
      {!data && !loadError && <p className="text-muted-foreground">Načítám…</p>}
      {data && (
        <>
          <header className="space-y-1">
            <p className="text-muted-foreground">
              {data.organization} · {data.property}
              {data.address ? `, ${data.address}` : ''}
            </p>
            <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">{data.document_title}</h1>
            <p className="text-muted-foreground">
              {data.document_kind} k podpisu pro {data.signer_name}
            </p>
          </header>

          <Panel aria-labelledby="document-heading" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="document-heading" className="font-display text-lg font-semibold">
                Dokument
              </h2>
              <div className="flex flex-wrap gap-2">
                {data.signed_file && (
                  <Button asChild size="default" className="min-h-10">
                    <a href={`${base}file/?signed=1&download=1`}>
                      <Download aria-hidden="true" />
                      Stáhnout podepsané PDF
                    </a>
                  </Button>
                )}
                <Button asChild variant="secondary" size="default" className="min-h-10">
                  <a href={`${base}file/?download=1`}>
                    <Download aria-hidden="true" />
                    Stáhnout PDF
                  </a>
                </Button>
              </div>
            </div>
            <iframe
              title={`Náhled dokumentu ${data.document_title}`}
              src={`${base}file/`}
              className="hidden h-[70vh] w-full rounded-lg ring-1 ring-border sm:block"
            />
            <p className="text-sm text-muted-foreground sm:hidden">
              Na telefonu si dokument otevřete tlačítkem Stáhnout PDF.
            </p>
            <p className="text-xs break-all text-muted-foreground">Otisk souboru SHA-256: {data.document_sha256}</p>
          </Panel>

          <Panel aria-labelledby="signers-heading" className="space-y-2">
            <h2 id="signers-heading" className="font-display text-lg font-semibold">
              Podpisy
            </h2>
            <ul className="space-y-1">
              {data.signers.map((s) => (
                <li key={`${s.role}-${s.name}`} className="flex flex-wrap items-center gap-2">
                  <span>
                    {s.role === 'landlord' ? 'Pronajímatel' : 'Nájemník'} {s.name}
                  </span>
                  <ToneBadge tone={s.status === 'signed' ? 'success' : s.status === 'declined' ? 'danger' : 'warning'}>
                    {SIGNER_STATUS[s.status]}
                    {s.signed_at ? ` ${formatDate(s.signed_at.slice(0, 10))}` : ''}
                  </ToneBadge>
                </li>
              ))}
            </ul>
          </Panel>

          {error && <Notice tone="danger">{error}</Notice>}

          {data.status === 'cancelled' && <Notice tone="danger">Pronajímatel žádost o podpis zrušil.</Notice>}
          {data.signer_status === 'signed' && (
            <Notice tone="success">
              Dokument jste podepsali.{' '}
              {data.status === 'completed'
                ? 'Podepsali ho už všichni, podepsané PDF jsme vám poslali e-mailem.'
                : 'Čeká se ještě na podpis pronajímatele.'}
            </Notice>
          )}
          {data.signer_status === 'declined' && (
            <Notice tone="danger">Podpis jste odmítli. Pronajímatel dostal váš důvod.</Notice>
          )}

          {data.status === 'pending' && data.signer_status === 'pending' && !declining && (
            <Panel aria-labelledby="sign-heading" className="space-y-4">
              <h2 id="sign-heading" className="font-display text-lg font-semibold">
                Podepsat
              </h2>
              <div className="flex min-h-11 items-start gap-2">
                <Checkbox id="agree" checked={agree} onCheckedChange={(v) => setAgree(v === true)} className="mt-1" />
                <Label htmlFor="agree" className="text-base leading-snug font-normal">
                  Přečetl/a jsem dokument a souhlasím s ním.
                </Label>
              </div>
              <p className="text-sm text-muted-foreground">
                Podpis potvrdíte jednorázovým kódem z e-mailu {data.email}. Uložíme čas podpisu, IP adresu a otisk
                dokumentu.
              </p>
              {codeSentTo || data.code_sent ? (
                <form onSubmit={sign} className="space-y-3">
                  {codeSentTo && <p role="status">Kód jsme poslali na {codeSentTo}. Platí 10 minut.</p>}
                  <Field
                    label="Kód z e-mailu"
                    name="code"
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    error={codeError}
                    required
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" disabled={busy || !agree || code.length !== 6}>
                      Podepsat dokument
                    </Button>
                    <Button type="button" variant="secondary" disabled={busy} onClick={() => void sendCode()}>
                      Poslat nový kód
                    </Button>
                  </div>
                </form>
              ) : (
                <Button disabled={busy || !agree} onClick={() => void sendCode()}>
                  Poslat kód na {data.email}
                </Button>
              )}
              <Button variant="link" className="px-0" onClick={() => setDeclining(true)}>
                Nesouhlasím, chci podpis odmítnout
              </Button>
            </Panel>
          )}

          {declining && (
            <Panel aria-labelledby="decline-heading">
              <form onSubmit={decline} className="space-y-3">
                <h2 id="decline-heading" className="font-display text-lg font-semibold">
                  Odmítnout podpis
                </h2>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="decline-reason">Důvod pro pronajímatele</Label>
                  <Textarea
                    id="decline-reason"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    required
                    className="bg-card"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" variant="danger" disabled={busy || !reason.trim()}>
                    Odmítnout podpis
                  </Button>
                  <Button type="button" variant="secondary" onClick={() => setDeclining(false)}>
                    Zpět
                  </Button>
                </div>
              </form>
            </Panel>
          )}
        </>
      )}
    </main>
  )
}

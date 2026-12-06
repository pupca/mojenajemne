import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { Separator } from '@/components/ui/separator'
import { Logo } from '../components/Layout'
import { Button, Field, Notice } from '../components/app-ui'
import { csrfToken } from '../lib/api'
import { useSession } from '../session'

/** Codes the server puts in ?chyba= when a Google login is refused. */
const GOOGLE_ERRORS: Record<string, string> = {
  'bez-pozvanky': 'Tento Google účet nemá pozvánku. Přihlaste se e-mailem, na který vám přišla pozvánka.',
  'neovereny-email': 'Google neověřil e-mail tohoto účtu. Zkuste jiný účet nebo heslo.',
  neaktivni: 'Účet je zablokovaný. Obraťte se na správce organizace.',
  pozastaveno: 'Organizace je pozastavená, přihlášení do ní teď nejde. Obraťte se na provozovatele MojeNajemne.cz.',
  'google-vypnuto': 'Přihlášení přes Google zatím není nastavené.',
  google: 'Přihlášení přes Google se nepodařilo. Zkuste to znovu.',
}

/** Reads the error once and removes it from the address bar. */
function takeLoginError(): string {
  const params = new URLSearchParams(window.location.search)
  const code = params.get('chyba')
  if (!code) return ''
  params.delete('chyba')
  const query = params.toString()
  window.history.replaceState(null, '', `${window.location.pathname}${query ? `?${query}` : ''}`)
  return GOOGLE_ERRORS[code] ?? GOOGLE_ERRORS.google
}

function GoogleIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4">
      <path
        fill="#4285F4"
        d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.4h6.5a5.5 5.5 0 0 1-2.4 3.6v3h3.9c2.2-2.1 3.5-5.1 3.5-8.7z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.2 0 6-1.1 7.9-2.9l-3.9-3c-1.1.7-2.4 1.2-4 1.2-3.1 0-5.7-2.1-6.6-4.9H1.4v3.1A12 12 0 0 0 12 24z"
      />
      <path fill="#FBBC05" d="M5.4 14.4a7.2 7.2 0 0 1 0-4.7V6.6h-4a12 12 0 0 0 0 10.9l4-3.1z" />
      <path fill="#EA4335" d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4A12 12 0 0 0 1.4 6.6l4 3.1C6.3 6.9 8.9 4.8 12 4.8z" />
    </svg>
  )
}

export function Login() {
  const { login, google } = useSession()
  const [error, setError] = useState(takeLoginError)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await login(String(form.get('username')), String(form.get('password')))
    } catch {
      setError('Přihlášení se nepodařilo. Zkontrolujte e-mail a heslo.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm space-y-4 rounded-[12px] border border-border bg-card p-6">
        <Logo />
        <h1 className="font-display text-2xl font-bold">Přihlášení</h1>
        {error && <Notice tone="danger">{error}</Notice>}
        {google && (
          <>
            {/* A real form POST: the browser leaves for Google and comes back via the callback. */}
            <form method="post" action="/accounts/google/login/?process=login">
              <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken()} />
              <Button type="submit" variant="secondary" className="w-full">
                <GoogleIcon />
                Přihlásit se přes Google
              </Button>
            </form>
            <div className="flex items-center gap-3 text-sm text-muted-foreground">
              <Separator className="flex-1" />
              nebo e-mailem
              <Separator className="flex-1" />
            </div>
          </>
        )}
        <form onSubmit={submit} className="space-y-4">
          <Field label="E-mail" name="username" type="email" autoComplete="username" required />
          <Field label="Heslo" name="password" type="password" autoComplete="current-password" required />
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? 'Přihlašuji…' : 'Přihlásit se'}
          </Button>
        </form>
        <Link to="/zapomenute-heslo" className="inline-flex min-h-6 items-center text-sm text-primary underline">
          Zapomněli jste heslo?
        </Link>
      </div>
    </main>
  )
}

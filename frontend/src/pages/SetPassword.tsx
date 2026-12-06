import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { Logo } from '../components/Layout'
import { Button, Field, Notice } from '../components/app-ui'
import { ApiError, api, fieldErrors } from '../lib/api'
import type { Me } from '../lib/types'
import { useSession } from '../session'

/** From a portal invitation or a reset e-mail: set a password and get logged in. */
export function SetPassword({ uid, token }: { uid: string; token: string }) {
  const { adopt } = useSession()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [invalid, setInvalid] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    document.title = 'Nastavení hesla · MojeNajemne.cz'
    api<{ email: string }>('/api/auth/password/check/', { method: 'POST', json: { uid, token } })
      .then((r) => setEmail(r.email))
      .catch((e) => setInvalid(e instanceof ApiError ? e.message : 'Odkaz se nepodařilo ověřit.'))
  }, [uid, token])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const password = String(form.get('password'))
    if (password !== String(form.get('password2'))) {
      setError('Hesla se neshodují.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const me = await api<Me>('/api/auth/password/set/', { method: 'POST', json: { uid, token, password } })
      await api('/api/auth/csrf/') // login rotates the CSRF token
      adopt(me)
      navigate(me.organizations.length ? '/prehled' : '/portal', { replace: true })
    } catch (e) {
      const fields = fieldErrors(e)
      setError(fields.password ?? fields.detail ?? 'Heslo se nepodařilo nastavit.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm space-y-4 rounded-[12px] border border-border bg-card p-6">
        <Logo />
        <h1 className="font-display text-2xl font-bold">Nastavení hesla</h1>
        {invalid ? (
          <>
            <Notice tone="danger">{invalid}</Notice>
            <Link to="/zapomenute-heslo" className="inline-flex min-h-6 items-center text-primary underline">
              Poslat nový odkaz
            </Link>
          </>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            {email && <p className="text-muted-foreground">Účet {email}</p>}
            {error && <Notice tone="danger">{error}</Notice>}
            <Field label="Nové heslo" name="password" type="password" autoComplete="new-password" required />
            <Field label="Heslo znovu" name="password2" type="password" autoComplete="new-password" required />
            <p className="text-sm text-muted-foreground">Aspoň 8 znaků, ne jen číslice a ne běžné heslo.</p>
            <Button type="submit" className="w-full" disabled={busy || !email}>
              {busy ? 'Ukládám…' : 'Nastavit heslo a přihlásit se'}
            </Button>
          </form>
        )}
      </div>
    </main>
  )
}

export function ForgotPassword() {
  const [sent, setSent] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    document.title = 'Zapomenuté heslo · MojeNajemne.cz'
  }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    const email = String(new FormData(event.currentTarget).get('email'))
    try {
      const r = await api<{ detail: string }>('/api/auth/password/reset/', { method: 'POST', json: { email } })
      setSent(r.detail)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm space-y-4 rounded-[12px] border border-border bg-card p-6">
        <Logo />
        <h1 className="font-display text-2xl font-bold">Zapomenuté heslo</h1>
        {sent ? (
          <Notice tone="success">{sent}</Notice>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <Field label="E-mail" name="email" type="email" autoComplete="email" required />
            <Button type="submit" className="w-full" disabled={busy}>
              Poslat odkaz na nové heslo
            </Button>
          </form>
        )}
        <Link to="/" className="inline-flex min-h-6 items-center text-primary underline">
          Zpět na přihlášení
        </Link>
      </div>
    </main>
  )
}

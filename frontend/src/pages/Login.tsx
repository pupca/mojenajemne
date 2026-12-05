import { useState, type FormEvent } from 'react'
import { Logo } from '../components/Layout'
import { Button, Field, Notice } from '../components/app-ui'
import { useSession } from '../session'

export function Login() {
  const { login } = useSession()
  const [error, setError] = useState('')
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
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-[12px] border border-border bg-card p-6">
        <Logo />
        <h1 className="font-display text-2xl font-bold">Přihlášení</h1>
        <p className="text-muted-foreground">Přístup je pouze na pozvánku.</p>
        {error && <Notice tone="danger">{error}</Notice>}
        <Field label="E-mail" name="username" type="email" autoComplete="username" required />
        <Field label="Heslo" name="password" type="password" autoComplete="current-password" required />
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? 'Přihlašuji…' : 'Přihlásit se'}
        </Button>
      </form>
    </main>
  )
}

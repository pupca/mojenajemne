import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from './lib/api'
import type { Me, Organization } from './lib/types'

type Session = {
  me: Me | null
  loading: boolean
  /** Google login is configured on the server. */
  google: boolean
  organization: Organization | null
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Takes over a session the server just started (after setting a password). */
  adopt: (me: Me) => void
}

const SessionContext = createContext<Session | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)
  const [google, setGoogle] = useState(false)

  useEffect(() => {
    api<{ google: boolean }>('/api/auth/csrf/')
      .then((auth) => {
        setGoogle(auth.google)
        return api<Me>('/api/auth/me/')
      })
      .then(setMe)
      .catch(() => setMe(null))
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    setMe(await api<Me>('/api/auth/login/', { method: 'POST', json: { username, password } }))
    await api('/api/auth/csrf/') // login rotates the CSRF token
  }, [])

  const logout = useCallback(async () => {
    await api('/api/auth/logout/', { method: 'POST' })
    setMe(null)
  }, [])

  // Organization switching comes with the overview screen; for now the first membership is active.
  const organization = me?.organizations[0] ?? null
  return (
    <SessionContext.Provider value={{ me, loading, google, organization, login, logout, adopt: setMe }}>
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession outside SessionProvider')
  return session
}

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from './lib/api'
import type { Me, Organization } from './lib/types'

type Session = {
  me: Me | null
  loading: boolean
  /** Google login is configured on the server. */
  google: boolean
  organization: Organization | null
  /** Switches the active organization (remembered in this browser). */
  selectOrganization: (id: number) => void
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Takes over a session the server just started (after setting a password). */
  adopt: (me: Me) => void
}

const SessionContext = createContext<Session | null>(null)
const ORG_KEY = 'mojenajemne.organization'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)
  const [google, setGoogle] = useState(false)
  const [selected, setSelected] = useState<number | null>(() => Number(localStorage.getItem(ORG_KEY)) || null)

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

  const selectOrganization = useCallback((id: number) => {
    localStorage.setItem(ORG_KEY, String(id))
    setSelected(id)
  }, [])

  // The organization chosen in this browser, else the first membership.
  const organization = me?.organizations.find((o) => o.id === selected) ?? me?.organizations[0] ?? null
  return (
    <SessionContext.Provider
      value={{ me, loading, google, organization, selectOrganization, login, logout, adopt: setMe }}
    >
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession outside SessionProvider')
  return session
}

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler } from './api'
import type { Me, User } from './types'

// Every account is a faculty member; there are no roles.
type AuthState = {
  user: Me | null
  ready: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null)
  const [ready, setReady] = useState(false)

  const logout = useCallback(() => { setToken(null); setUser(null) }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    if (!getToken()) { setReady(true); return }
    api<Me>('/api/me').then(setUser).catch(() => setToken(null)).finally(() => setReady(true))
  }, [logout])

  const login = useCallback(async (username: string, password: string) => {
    const r = await api<{ token: string; user: User }>('/api/login', { body: { username, password } })
    setToken(r.token)
    setUser(r.user)
    // designation and department come from /api/me; the menu shows them once they arrive
    api<Me>('/api/me').then(setUser).catch(() => {})
  }, [])

  return <AuthContext.Provider value={{ user, ready, login, logout }}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}

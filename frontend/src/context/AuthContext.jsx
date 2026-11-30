import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { UNAUTHORIZED_EVENT } from '../constants'
import * as authService from '../services/authService'
import { getBusinessProfile } from '../services/businessService'

const AuthContext = createContext(null)

/**
 * Session state for the whole app: the signed-in user, whether onboarding is
 * done, and the business profile (for greetings and the sidebar).
 * status: 'loading' | 'authenticated' | 'anonymous'
 */
export function AuthProvider({ children }) {
  const [status, setStatus] = useState('loading')
  const [user, setUser] = useState(null)
  const [onboardingComplete, setOnboardingComplete] = useState(false)
  const [profile, setProfile] = useState(null)

  const applySession = useCallback(async (result) => {
    setUser(result.user)
    setOnboardingComplete(result.onboarding_complete)
    setStatus('authenticated')
    try {
      setProfile(await getBusinessProfile())
    } catch {
      setProfile(null)
    }
  }, [])

  const clearSession = useCallback(() => {
    setUser(null)
    setProfile(null)
    setOnboardingComplete(false)
    setStatus('anonymous')
  }, [])

  // Restore the session from the cookie on first load.
  useEffect(() => {
    let ignore = false
    authService
      .getMe()
      .then((r) => !ignore && applySession(r))
      .catch(() => !ignore && clearSession())
    return () => {
      ignore = true
    }
  }, [applySession, clearSession])

  // Any 401 from the API means the session expired.
  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, clearSession)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, clearSession)
  }, [clearSession])

  const login = useCallback(
    async (email, password) => {
      const result = await authService.continueWithEmail(email, password)
      await applySession(result)
      return result
    },
    [applySession],
  )

  const logout = useCallback(async () => {
    try {
      await authService.logout()
    } finally {
      clearSession()
    }
  }, [clearSession])

  const value = useMemo(
    () => ({
      status,
      user,
      profile,
      onboardingComplete,
      login,
      logout,
      setProfile,
      markOnboardingComplete: () => setOnboardingComplete(true),
    }),
    [status, user, profile, onboardingComplete, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}

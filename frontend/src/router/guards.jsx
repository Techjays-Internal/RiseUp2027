import { Navigate, Outlet, useLocation } from 'react-router'
import { FullPageSpinner } from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { useAuth } from '../context/AuthContext.jsx'

/** Signed-in users only; remembers where they were going. */
export function RequireAuth() {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'anonymous') return <Navigate to={ROUTES.login} replace state={{ from: location }} />
  return <Outlet />
}

/** The app itself: signed in AND onboarded; otherwise send to onboarding. */
export function RequireOnboarded() {
  const { onboardingComplete } = useAuth()
  if (!onboardingComplete) return <Navigate to={ROUTES.onboarding} replace />
  return <Outlet />
}

/** Login page: already signed-in users skip it. */
export function GuestOnly() {
  const { status, onboardingComplete } = useAuth()
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'authenticated') return <Navigate to={onboardingComplete ? ROUTES.app : ROUTES.onboarding} replace />
  return <Outlet />
}

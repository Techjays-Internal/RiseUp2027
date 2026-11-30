import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import { ROUTES } from '../../constants'
import { useAuth } from '../../context/AuthContext.jsx'
import Button from '../ui/Button.jsx'
import Logo from '../ui/Logo.jsx'

export default function PublicHeader() {
  const { status, onboardingComplete } = useAuth()
  const signedIn = status === 'authenticated'

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-200/70 bg-white/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link to={ROUTES.home} aria-label="Home">
          <Logo />
        </Link>
        <nav className="flex items-center gap-2">
          <a href="#how-it-works" className="hidden px-3 text-sm font-medium text-zinc-600 hover:text-zinc-900 sm:block">
            How it works
          </a>
          {signedIn ? (
            <Button as={Link} to={onboardingComplete ? ROUTES.app : ROUTES.onboarding} size="sm" rightIcon={ArrowRight}>
              Open app
            </Button>
          ) : (
            <>
              <Button as={Link} to={ROUTES.login} variant="ghost" size="sm">
                Sign in
              </Button>
              <Button as={Link} to={ROUTES.login} size="sm">
                Get started
              </Button>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}

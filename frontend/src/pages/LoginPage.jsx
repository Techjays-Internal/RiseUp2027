import { CircleCheck } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router'
import LoginForm from '../components/auth/LoginForm.jsx'
import Logo from '../components/ui/Logo.jsx'
import { ROUTES } from '../constants'
import { useAuth } from '../context/AuthContext.jsx'

const POINTS = [
  'Forecast tomorrow’s demand for every product',
  'Cut waste and stock-outs across your products',
  'Ask questions about your sales in plain words',
  'Assistants that remember your business',
]

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const handleSubmit = async (email, password) => {
    const result = await login(email, password)
    if (result.is_new || !result.onboarding_complete) {
      navigate(ROUTES.onboarding, { replace: true })
    } else {
      const from = location.state?.from?.pathname
      navigate(from && from.startsWith(ROUTES.app) ? from : ROUTES.app, { replace: true })
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Brand panel */}
      <aside className="relative hidden overflow-hidden bg-brand-900 lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div className="pointer-events-none absolute -top-24 -right-24 h-96 w-96 rounded-full bg-brand-600/40 blur-3xl" aria-hidden="true" />
        <div className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-amber-400/20 blur-3xl" aria-hidden="true" />
        <Link to={ROUTES.home} className="relative">
          <Logo inverted />
        </Link>
        <div className="relative">
          <h2 className="text-3xl font-bold tracking-tight text-white">
            Your evening number-cruncher, so tomorrow's order is right.
          </h2>
          <ul className="mt-8 space-y-3">
            {POINTS.map((p) => (
              <li key={p} className="flex items-center gap-3 text-brand-100">
                <CircleCheck className="h-5 w-5 text-brand-300" /> {p}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-sm text-brand-200/80">Forecasts by Google TimesFM · Your data stays in your account</p>
      </aside>

      {/* Form */}
      <main className="flex items-center justify-center bg-white px-4 py-12 sm:px-6">
        <div className="w-full max-w-sm">
          <Link to={ROUTES.home} className="mb-10 inline-block lg:hidden">
            <Logo />
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-zinc-900">Welcome</h1>
          <p className="mt-1.5 mb-8 text-sm text-zinc-600">Sign in, or create your account — just enter your email.</p>
          <LoginForm onSubmit={handleSubmit} />
        </div>
      </main>
    </div>
  )
}

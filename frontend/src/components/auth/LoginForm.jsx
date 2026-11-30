import { ArrowRight, Eye, EyeOff, Lock, Mail } from 'lucide-react'
import { useState } from 'react'
import { MIN_PASSWORD_LENGTH } from '../../constants'
import Alert from '../ui/Alert.jsx'
import Button from '../ui/Button.jsx'
import { Field, Input } from '../ui/Input.jsx'

export default function LoginForm({ onSubmit }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  const tooShort = password.length > 0 && password.length < MIN_PASSWORD_LENGTH

  const submit = async (e) => {
    e.preventDefault()
    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters.`)
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      await onSubmit(email.trim(), password)
    } catch (err) {
      setError(err.message)
      setSubmitting(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      {error && <Alert>{error}</Alert>}

      <Field label="Email" htmlFor="email">
        <Input
          id="email"
          type="email"
          icon={Mail}
          autoComplete="email"
          autoFocus
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@yourbusiness.com"
        />
      </Field>

      <Field
        label="Password"
        htmlFor="password"
        error={tooShort ? `At least ${MIN_PASSWORD_LENGTH} characters` : null}
        hint="New here? This becomes your password."
      >
        <div className="relative">
          <Input
            id="password"
            type={showPassword ? 'text' : 'password'}
            icon={Lock}
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            invalid={tooShort}
            className="pr-10"
            placeholder="••••••••"
          />
          <button
            type="button"
            onClick={() => setShowPassword((v) => !v)}
            className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md p-1.5 text-zinc-400 hover:text-zinc-700"
            aria-label={showPassword ? 'Hide password' : 'Show password'}
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>
      </Field>

      <Button type="submit" size="lg" className="w-full" loading={submitting} disabled={!email || !password} rightIcon={ArrowRight}>
        Continue
      </Button>

      <p className="text-center text-xs text-zinc-500">
        Signing in with a new email creates your account automatically.
      </p>
    </form>
  )
}

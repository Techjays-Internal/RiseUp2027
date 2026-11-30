import { ArrowRight, Bot, LogOut, Store } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import ChatComposer from '../components/chat/ChatComposer.jsx'
import ChatMessages from '../components/chat/ChatMessages.jsx'
import ProfileSummary from '../components/onboarding/ProfileSummary.jsx'
import Alert from '../components/ui/Alert.jsx'
import Button from '../components/ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import Logo from '../components/ui/Logo.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { ROUTES } from '../constants'
import { useAuth } from '../context/AuthContext.jsx'
import { useOnboardingChat } from '../hooks/useOnboardingChat'

export default function OnboardingPage() {
  const { user, profile, setProfile, onboardingComplete, markOnboardingComplete, logout } = useAuth()
  const [params] = useSearchParams()
  const editing = params.get('mode') === 'edit' && onboardingComplete
  const navigate = useNavigate()

  const { ready, messages, complete, sending, error, send } = useOnboardingChat({ restart: editing, onProfile: setProfile })

  const finish = () => {
    markOnboardingComplete()
    navigate(editing ? ROUTES.profile : ROUTES.app)
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to={ROUTES.home}>
            <Logo />
          </Link>
          <div className="flex items-center gap-2">
            {editing && (
              <Button as={Link} to={ROUTES.profile} variant="ghost" size="sm">
                Cancel
              </Button>
            )}
            <span className="hidden text-sm text-zinc-500 sm:block">{user?.email}</span>
            <Button variant="ghost" size="sm" leftIcon={LogOut} onClick={logout}>
              Sign out
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <div className="mb-6">
          <p className="text-sm font-medium text-brand-700">{editing ? 'Business profile' : 'Step 1 of 2'}</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-zinc-900">
            {editing ? 'Update your business details' : 'Let’s get to know your business'}
          </h1>
          <p className="mt-1 text-sm text-zinc-600">
            {editing
              ? 'Tell the assistant what changed — it updates only that.'
              : 'A quick chat so every forecast and answer is tailored to you. English or Tamil, whatever is easier.'}
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="flex h-[36rem] flex-col lg:col-span-2">
            <CardHeader
              icon={Bot}
              title="Onboarding assistant"
              description={complete ? 'All set' : 'Answers are saved as you go'}
              actions={
                complete && (
                  <Button size="sm" rightIcon={ArrowRight} onClick={finish}>
                    {editing ? 'Done' : 'Go to dashboard'}
                  </Button>
                )
              }
            />
            {error && (
              <div className="px-5 pt-4">
                <Alert>{error}</Alert>
              </div>
            )}
            {ready ? (
              <>
                <ChatMessages messages={messages} typing={sending} userName={profile?.owner_name || user?.email} />
                <ChatComposer
                  onSend={send}
                  busy={sending}
                  disabled={complete}
                  placeholder={complete ? 'All set — head to your dashboard.' : 'Type your answer…'}
                />
              </>
            ) : (
              !error && (
                <div className="flex flex-1 items-center justify-center">
                  <Spinner label="Starting…" />
                </div>
              )
            )}
          </Card>

          <Card>
            <CardHeader icon={Store} title="Your business" description="Fills in as you chat" />
            <CardBody>
              <ProfileSummary profile={profile} />
            </CardBody>
          </Card>
        </div>
      </main>
    </div>
  )
}

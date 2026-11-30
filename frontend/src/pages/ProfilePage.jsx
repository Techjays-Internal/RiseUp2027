import { Bot, Mail, Pencil, Store } from 'lucide-react'
import { Link } from 'react-router'
import MemoryList from '../components/memory/MemoryList.jsx'
import ProfileSummary from '../components/onboarding/ProfileSummary.jsx'
import Button from '../components/ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import { ROUTES } from '../constants'
import { useAuth } from '../context/AuthContext.jsx'
import { formatDate } from '../utils/format'

export default function ProfilePage() {
  const { user, profile } = useAuth()

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card>
          <CardHeader
            icon={Store}
            title={profile?.business_name || 'Your business'}
            description="Every assistant uses these details in its plans and answers."
            actions={
              <Button as={Link} to={`${ROUTES.onboarding}?mode=edit`} variant="secondary" size="sm" leftIcon={Pencil}>
                Edit with assistant
              </Button>
            }
          />
          <CardBody>
            <ProfileSummary profile={profile} showProgress={false} />
          </CardBody>
        </Card>
        <MemoryList />
      </div>

      <div className="space-y-6">
        <Card>
          <CardHeader icon={Mail} title="Account" />
          <CardBody className="space-y-3 text-sm">
            <div>
              <p className="text-xs text-zinc-500">Email</p>
              <p className="font-medium text-zinc-900">{user?.email}</p>
            </div>
            <div>
              <p className="text-xs text-zinc-500">Member since</p>
              <p className="font-medium text-zinc-900">{formatDate(user?.created_at)}</p>
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardBody className="flex gap-3">
            <Bot className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
            <p className="text-sm leading-relaxed text-zinc-600">
              To change anything — new products, different hours, another language — open the assistant and just say
              what changed. Conversations are saved, so assistants pick up where you left off.
            </p>
          </CardBody>
        </Card>
      </div>
    </div>
  )
}

import { Brain, Trash2 } from 'lucide-react'
import { useMemories } from '../../hooks/useMemories'
import { formatDate } from '../../utils/format'
import Alert from '../ui/Alert.jsx'
import Badge from '../ui/Badge.jsx'
import { Card, CardBody, CardHeader } from '../ui/Card.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import Spinner from '../ui/Spinner.jsx'

const CATEGORY_TONE = { preference: 'brand', pattern: 'info', event: 'warning', feedback: 'neutral', fact: 'neutral' }
const SOURCE_LABEL = { onboarding: 'Onboarding', data_analyst: 'Data chat', demand_planner: 'Planner' }

export default function MemoryList() {
  const { memories, error, remove } = useMemories()

  return (
    <Card>
      <CardHeader
        icon={Brain}
        title="What the assistants remember"
        description="Long-term memory shared by all assistants. Delete anything that's wrong or outdated."
      />
      <CardBody>
        {error && <Alert className="mb-3">{error}</Alert>}
        {memories === null ? (
          <div className="flex justify-center py-6">
            <Spinner />
          </div>
        ) : memories.length === 0 ? (
          <EmptyState
            icon={Brain}
            title="Nothing remembered yet"
            description="Tell an assistant about busy days, suppliers or preferences — it will remember for next time."
            className="py-6"
          />
        ) : (
          <ul className="divide-y divide-zinc-100">
            {memories.map((m) => (
              <li key={m.id} className="group flex items-start gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm leading-relaxed text-zinc-800">{m.content}</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2">
                    <Badge tone={CATEGORY_TONE[m.category]} className="capitalize">
                      {m.category}
                    </Badge>
                    <span className="text-[11px] text-zinc-400">
                      {SOURCE_LABEL[m.source] || m.source} · {formatDate(m.updated_at, { short: true })}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => remove(m.id)}
                  className="rounded-md p-1.5 text-zinc-300 transition hover:bg-rose-50 hover:text-rose-600 sm:opacity-0 sm:group-hover:opacity-100 focus:opacity-100"
                  aria-label="Forget this"
                  title="Forget this"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  )
}

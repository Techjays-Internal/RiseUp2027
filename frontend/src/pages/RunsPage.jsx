import { ChevronRight, History } from 'lucide-react'
import { useEffect, useState } from 'react'
import JobTimeline from '../components/plan/JobTimeline.jsx'
import ReportView from '../components/plan/ReportView.jsx'
import Alert from '../components/ui/Alert.jsx'
import { StatusBadge } from '../components/ui/Badge.jsx'
import { Card, CardBody, CardHeader } from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import { useJob } from '../hooks/useJob'
import { listJobs } from '../services/jobService'
import { cn } from '../utils/cn'
import { formatDate, formatDateTime } from '../utils/format'

export default function RunsPage() {
  const [jobs, setJobs] = useState(null)
  const [error, setError] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const { job } = useJob(selectedId)

  useEffect(() => {
    let ignore = false
    listJobs({ limit: 50 })
      .then((list) => {
        if (ignore) return
        setJobs(list)
        setSelectedId((cur) => cur ?? list[0]?.id ?? null)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  if (error) return <Alert>{error}</Alert>
  if (!jobs) {
    return (
      <div className="flex justify-center py-24">
        <Spinner label="Loading history…" />
      </div>
    )
  }
  if (!jobs.length) {
    return (
      <Card>
        <EmptyState icon={History} title="No plans yet" description="Plans you generate from the dashboard will show up here." />
      </Card>
    )
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card className="lg:col-span-1">
        <CardHeader title="All plans" description={`${jobs.length} run${jobs.length === 1 ? '' : 's'}`} />
        <ul className="scrollbar-thin max-h-[70vh] divide-y divide-zinc-100 overflow-y-auto">
          {jobs.map((j) => (
            <li key={j.id}>
              <button
                type="button"
                onClick={() => setSelectedId(j.id)}
                className={cn(
                  'flex w-full items-center gap-3 px-5 py-3.5 text-left transition-colors hover:bg-zinc-50',
                  j.id === selectedId && 'bg-brand-50/60',
                )}
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-zinc-900">
                    {j.target_date ? `For ${formatDate(j.target_date)}` : 'Plan'}
                  </p>
                  <p className="truncate text-xs text-zinc-500">
                    {j.dataset_filename} · {formatDateTime(j.created_at)}
                  </p>
                </div>
                <StatusBadge status={j.status} />
                <ChevronRight className="h-4 w-4 text-zinc-300" />
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader title="Plan details" description={job?.notes ? `Note: ${job.notes}` : 'Select a plan to see it'} />
        <CardBody className="space-y-5">
          {!job ? (
            <div className="flex justify-center py-12">
              <Spinner />
            </div>
          ) : (
            <>
              {job.status !== 'done' && <JobTimeline job={job} />}
              {job.status === 'failed' && job.error && <Alert>{job.error}</Alert>}
              {job.status === 'done' && <ReportView job={job} />}
            </>
          )}
        </CardBody>
      </Card>
    </div>
  )
}

import { CalendarClock, WandSparkles } from 'lucide-react'
import { useState } from 'react'
import { useJob } from '../../hooks/useJob'
import { useLatestJobId } from '../../hooks/useLatestJob'
import { createJob } from '../../services/jobService'
import { ACTIVE_JOB_STATUSES } from '../../constants'
import Alert from '../ui/Alert.jsx'
import Button from '../ui/Button.jsx'
import { Card, CardBody, CardHeader } from '../ui/Card.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import { Textarea } from '../ui/Input.jsx'
import JobTimeline from './JobTimeline.jsx'
import ReportView from './ReportView.jsx'

export default function PlanCard({ datasetId }) {
  const latestJobId = useLatestJobId(datasetId)
  const [started, setStarted] = useState({ datasetId: null, jobId: null })
  const jobId = started.datasetId === datasetId ? started.jobId : latestJobId
  const { job } = useJob(jobId)

  const [notes, setNotes] = useState('')
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState(null)

  const running = job && ACTIVE_JOB_STATUSES.includes(job.status)

  const generate = async () => {
    setStarting(true)
    setError(null)
    try {
      const created = await createJob(datasetId, notes.trim())
      setStarted({ datasetId, jobId: created.id })
    } catch (e) {
      setError(e.message)
    } finally {
      setStarting(false)
    }
  }

  return (
    <Card>
      <CardHeader
        icon={CalendarClock}
        title="Tomorrow's plan"
        description="The Demand Planner analyses your history, forecasts with TimesFM and recommends quantities."
      />
      <CardBody className="space-y-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <Textarea
            rows={1}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            maxLength={1000}
            placeholder="Anything special tomorrow? e.g. holiday, promotion, rain expected, closing early"
            className="min-h-10 flex-1 resize-none"
            aria-label="Notes for tomorrow"
          />
          <Button onClick={generate} loading={starting} disabled={running} leftIcon={WandSparkles}>
            {job ? 'Generate new plan' : 'Generate plan'}
          </Button>
        </div>
        {error && <Alert>{error}</Alert>}

        {job ? (
          <>
            {(running || job.status === 'failed') && <JobTimeline job={job} />}
            {job.status === 'failed' && job.error && <Alert title="The plan couldn't be generated">{job.error}</Alert>}
            {job.status === 'done' && <ReportView job={job} />}
          </>
        ) : (
          !jobId && (
            <EmptyState
              icon={WandSparkles}
              title="No plan yet for this file"
              description="Add a note if tomorrow is unusual, then generate. It takes about a minute."
              className="py-8"
            />
          )
        )}
      </CardBody>
    </Card>
  )
}

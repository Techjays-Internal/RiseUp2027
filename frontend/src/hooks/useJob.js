import { useState } from 'react'
import { ACTIVE_JOB_STATUSES, JOB_POLL_MS } from '../constants'
import { getJob } from '../services/jobService'
import { usePolling } from './usePolling'

/** Polls a job until it is done or failed. */
export function useJob(jobId, onFinished) {
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)
  const active = Boolean(jobId) && (!job || job.id !== jobId || ACTIVE_JOB_STATUSES.includes(job.status))

  usePolling(
    async () => {
      try {
        const next = await getJob(jobId)
        setJob(next)
        setError(null)
        if (!ACTIVE_JOB_STATUSES.includes(next.status)) onFinished?.(next)
      } catch (e) {
        setError(e.message)
      }
    },
    JOB_POLL_MS,
    active,
  )

  return { job: job && job.id === jobId ? job : null, error }
}

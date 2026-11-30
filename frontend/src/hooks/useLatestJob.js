import { useEffect, useState } from 'react'
import { listJobs } from '../services/jobService'

/** Id of the most recent plan run for a dataset (so the dashboard shows it on load). */
export function useLatestJobId(datasetId) {
  const [latest, setLatest] = useState({ datasetId: null, jobId: null })

  useEffect(() => {
    if (!datasetId) return undefined
    let ignore = false
    listJobs({ datasetId, limit: 1 })
      .then((jobs) => !ignore && setLatest({ datasetId, jobId: jobs[0]?.id ?? null }))
      .catch(() => !ignore && setLatest({ datasetId, jobId: null }))
    return () => {
      ignore = true
    }
  }, [datasetId])

  return latest.datasetId === datasetId ? latest.jobId : null
}

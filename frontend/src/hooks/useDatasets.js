import { useCallback, useEffect, useState } from 'react'
import { JOB_POLL_MS } from '../constants'
import { getDataset, listDatasets, retryCleaning, uploadDataset } from '../services/datasetService'
import { usePolling } from './usePolling'

const toListItem = (s) => ({
  id: s.id,
  filename: s.filename,
  uploaded_at: s.uploaded_at,
  status: s.status,
  start_date: s.start_date,
  end_date: s.end_date,
  days: s.days,
  item_count: s.item_count,
})

/**
 * The user's uploaded files, the selected one (newest by default) and its summary.
 * While the selected file is being cleaned, its summary is polled until it is ready or failed.
 */
export function useDatasets() {
  const [datasets, setDatasets] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let ignore = false
    listDatasets()
      .then((list) => {
        if (ignore) return
        setDatasets(list)
        setSelectedId((cur) => cur ?? list[0]?.id ?? null)
      })
      .catch((e) => !ignore && setError(e.message))
      .finally(() => !ignore && setLoading(false))
    return () => {
      ignore = true
    }
  }, [])

  const applySummary = useCallback((s) => {
    setSummary(s)
    setDatasets((list) => list.map((d) => (d.id === s.id ? toListItem(s) : d)))
  }, [])

  useEffect(() => {
    if (!selectedId) return undefined
    let ignore = false
    getDataset(selectedId)
      .then((s) => !ignore && applySummary(s))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [selectedId, applySummary])

  const cleaning = summary?.id === selectedId && summary?.status === 'cleaning'
  usePolling(
    async () => {
      try {
        applySummary(await getDataset(selectedId))
      } catch {
        /* keep polling; transient errors show up in the health pill */
      }
    },
    JOB_POLL_MS,
    cleaning,
  )

  const upload = useCallback(async (file) => {
    const created = await uploadDataset(file)
    setSummary(created)
    setSelectedId(created.id)
    setDatasets((list) => [toListItem(created), ...list])
    return created
  }, [])

  const retry = useCallback(async () => {
    if (!selectedId) return
    applySummary(await retryCleaning(selectedId))
  }, [selectedId, applySummary])

  return {
    datasets,
    selectedId,
    select: setSelectedId,
    summary: summary?.id === selectedId ? summary : null,
    loading,
    error,
    upload,
    retry,
  }
}

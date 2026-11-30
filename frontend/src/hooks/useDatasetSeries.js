import { useEffect, useState } from 'react'
import { getDatasetSeries } from '../services/datasetService'

/** Chart data for one file. Keeps the previous file's data while the next loads (no flash). */
export function useDatasetSeries(datasetId) {
  const [series, setSeries] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!datasetId) return undefined
    let ignore = false
    getDatasetSeries(datasetId)
      .then((s) => !ignore && setSeries(s))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [datasetId])

  return { series, loading: series?.dataset_id !== datasetId, error }
}

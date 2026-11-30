import { request } from '../api/client'

export function uploadDataset(file) {
  const form = new FormData()
  form.append('file', file)
  return request('/datasets', { method: 'POST', body: form })
}

export function listDatasets(limit = 20) {
  return request(`/datasets?limit=${limit}`)
}

export function getDataset(id) {
  return request(`/datasets/${id}`)
}

/** Daily sold/wasted per product on a shared date axis (for charts). */
export function getDatasetSeries(id) {
  return request(`/datasets/${id}/series`)
}

/** Re-run cleaning from the stored raw upload (e.g. after a failure). */
export function retryCleaning(id) {
  return request(`/datasets/${id}/clean`, { method: 'POST' })
}

import { request } from '../api/client'

export function createJob(datasetId, notes) {
  return request('/jobs', { method: 'POST', body: { dataset_id: datasetId, notes: notes || null } })
}

export function getJob(id) {
  return request(`/jobs/${id}`)
}

export function listJobs({ datasetId, limit = 20 } = {}) {
  const params = new URLSearchParams({ limit: String(limit) })
  if (datasetId) params.set('dataset_id', datasetId)
  return request(`/jobs?${params}`)
}

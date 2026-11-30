import { request } from '../api/client'

/** Long-term memories the agents saved about this business. */
export function listMemories() {
  return request('/memories')
}

export function deleteMemory(id) {
  return request(`/memories/${id}`, { method: 'DELETE' })
}

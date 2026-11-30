import { request } from '../api/client'

export function getBusinessProfile() {
  return request('/business/profile')
}

export function resetBusinessProfile() {
  return request('/business/profile', { method: 'DELETE' })
}

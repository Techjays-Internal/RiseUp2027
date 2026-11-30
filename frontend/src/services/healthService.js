import { request } from '../api/client'

export function getHealth() {
  return request('/health')
}

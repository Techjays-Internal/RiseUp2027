import { request } from '../api/client'

export function startOnboarding(restart = false) {
  return request('/onboarding/sessions', { method: 'POST', body: { restart } })
}

export function sendOnboardingMessage(sessionId, content) {
  return request(`/onboarding/sessions/${sessionId}/messages`, { method: 'POST', body: { content } })
}

import { request } from '../api/client'

/** Signs in, or creates the account if the email is new. */
export function continueWithEmail(email, password) {
  return request('/auth/continue', { method: 'POST', body: { email, password }, skipAuthEvent: true })
}

export function getMe() {
  return request('/auth/me', { skipAuthEvent: true })
}

export function logout() {
  return request('/auth/logout', { method: 'POST', skipAuthEvent: true })
}

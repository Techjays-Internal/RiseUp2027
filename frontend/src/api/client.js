import { API_BASE, UNAUTHORIZED_EVENT } from '../constants'

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

function detailToMessage(detail) {
  if (!detail) return null
  if (typeof detail === 'string') return detail
  // FastAPI validation errors: [{loc, msg}, ...]
  if (Array.isArray(detail)) {
    return detail.map((d) => `${d.loc?.at(-1) ? `${d.loc.at(-1)}: ` : ''}${d.msg}`).join('; ')
  }
  return JSON.stringify(detail)
}

/**
 * JSON fetch wrapper. The session lives in an httpOnly cookie, so requests just
 * include credentials. A 401 (except on the login call itself) broadcasts an
 * event so the auth context can send the user back to sign-in.
 */
export async function request(path, { method = 'GET', body, signal, skipAuthEvent = false } = {}) {
  const isForm = body instanceof FormData
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      signal,
      headers: isForm || body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: isForm || body === undefined ? body : JSON.stringify(body),
    })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError('Cannot reach the server. Is the backend running?', 0)
  }

  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && !skipAuthEvent) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    throw new ApiError(detailToMessage(data?.detail) || `Request failed (${res.status})`, res.status)
  }
  return data
}

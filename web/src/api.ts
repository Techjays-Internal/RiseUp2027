// Typed fetch helpers for the Luna API. Every helper throws ApiError on failure, with the server's
// `detail` turned into a readable message.

import type {
  ApplyRequest,
  ApplyResponse,
  Edit,
  EvalReport,
  PreviewResponse,
  EvalSummary,
  RunStatus,
  RunSummary,
  Scene,
  SceneSummary,
  StartRunRequest,
  StartRunResponse,
  VerifyResult,
} from './types'

export class ApiError extends Error {
  /** HTTP status, or 0 when the server could not be reached. */
  readonly status: number
  /** The raw `detail` from the response body (string, object or list). */
  readonly detail: unknown
  /** Set when an Apply was refused because the geometry check failed (HTTP 409). */
  readonly verify?: VerifyResult

  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    if (isObject(detail) && isObject(detail.verify)) {
      this.verify = detail.verify as unknown as VerifyResult
    }
  }
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

/** FastAPI sends `detail` as a string, as `{message, ...}` (Apply refusals) or as a list (validation errors). */
function detailMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail)) {
    const parts = detail.map((d) => {
      if (!isObject(d)) return String(d)
      const loc = Array.isArray(d.loc) ? d.loc.filter((p) => p !== 'body').join('.') : ''
      return loc ? `${loc}: ${String(d.msg)}` : String(d.msg ?? JSON.stringify(d))
    })
    if (parts.length) return parts.join('; ')
  }
  if (isObject(detail) && typeof detail.message === 'string') return detail.message
  return fallback
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    })
  } catch (err) {
    throw new ApiError(0, `Cannot reach the Luna server (${err instanceof Error ? err.message : String(err)}).`)
  }
  const text = await res.text()
  let body: unknown = null
  if (text) {
    try {
      body = JSON.parse(text)
    } catch {
      body = text
    }
  }
  if (!res.ok) {
    const detail = isObject(body) && 'detail' in body ? body.detail : body
    throw new ApiError(res.status, detailMessage(detail, `${res.status} ${res.statusText || 'request failed'}`), detail)
  }
  return body as T
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

const seg = encodeURIComponent

// ---------------------------------------------------------------- scenes

export const listScenes = () => request<SceneSummary[]>('/api/scenes')

export const getScene = (sceneId: string) => request<Scene>(`/api/scenes/${seg(sceneId)}`)

/** Reload the scene file, dropping every applied fix. Returns the fresh state. */
export const resetScene = (sceneId: string) => post<Scene>(`/api/scenes/${seg(sceneId)}/reset`)

/** Apply a fix. The server re-verifies it; on a failed check it throws ApiError (status 409) with `.verify` set. */
export const applyFix = (sceneId: string, body: ApplyRequest) =>
  post<ApplyResponse>(`/api/scenes/${seg(sceneId)}/apply`, { title: '', ...body })

/** Preview a fix without storing it: the edited scene, the verify result and the ids of changed elements. */
export const previewFix = (sceneId: string, body: { clash_id: string; edits: Edit[] }) =>
  post<PreviewResponse>(`/api/scenes/${seg(sceneId)}/preview`, body)

// ---------------------------------------------------------------- runs

export const startRun = (body: StartRunRequest) => post<StartRunResponse>('/api/runs', { mode: 'graph', ...body })

export const getRun = (runId: string) => request<RunStatus>(`/api/runs/${seg(runId)}`)

/** Every run trace, newest first. */
export const listRuns = () => request<RunSummary[]>('/api/runs')

// ---------------------------------------------------------------- evals

export const listEvals = () => request<EvalSummary[]>('/api/evals')

export const getEval = (name: string) => request<EvalReport>(`/api/evals/${seg(name)}`)

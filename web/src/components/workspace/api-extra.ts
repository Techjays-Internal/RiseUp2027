// Extra API helpers for the workspace: undo the last applied fix and export the current scene file.
import { ApiError } from '../../api'
import type { Scene } from '../../types'

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

function messageOf(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail) return detail
  if (isObject(detail) && typeof detail.message === 'string' && detail.message) return detail.message
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d) => (isObject(d) && typeof d.msg === 'string' ? d.msg : JSON.stringify(d)))
      .join('; ')
  }
  return fallback
}

/** Undo the last applied fix on a scene. Returns the scene state after the undo. */
export async function undoFix(sceneId: string): Promise<Scene> {
  let res: Response
  try {
    res = await fetch(`/api/scenes/${encodeURIComponent(sceneId)}/undo`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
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
    throw new ApiError(res.status, messageOf(detail, `${res.status} ${res.statusText || 'undo failed'}`), detail)
  }
  return body as Scene
}

/** URL that downloads the current state of a scene as a scene JSON file. */
export function exportSceneUrl(sceneId: string): string {
  return `/api/scenes/${encodeURIComponent(sceneId)}/export`
}

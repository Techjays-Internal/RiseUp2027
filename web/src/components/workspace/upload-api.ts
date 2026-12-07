// Model upload API: send a CSV, JSON, IFC or PDF file to Luna, open a sample file, remove an upload.
// Kept here (not in api.ts) so the upload feature stays in one place.
import { ApiError, listScenes } from '../../api'
import type { Scene, SceneSummary } from '../../types'

export type UploadSource = 'csv' | 'json' | 'ifc' | 'pdf'

/** What the server says after importing a file: the new scene id and what it found. */
export interface UploadResult {
  id: string
  title: string
  source: UploadSource
  filename: string
  elements: number
  clashes: number
  warnings: string[]
  /** Set when the file was a whole building: one scene per storey (`id` is the first storey with clashes). */
  building?: BuildingInfo | null
}

/** One storey of an uploaded building, as a scene of its own. */
export interface BuildingStorey {
  id: string
  name: string
  scene_id: string
  clashes: number
  elements: number
  elevation?: number
  void?: { bottom: number; top: number }
}

/** GET /api/buildings/{id}, and `building` in an upload result. */
export interface BuildingInfo {
  id: string
  title: string
  storeys: BuildingStorey[]
}

/** On a storey scene in GET /api/scenes: the building it belongs to. */
export interface SceneBuildingRef {
  id: string
  title: string
  storey: string
  storey_name: string
}

/** A sample file shipped with Luna (GET /api/samples). */
export interface SampleFile {
  name: string
  title: string
  description: string
  source: UploadSource
  size: number
}

/** GET /api/scenes items: built-in scenes plus the user's uploads. */
export interface SceneListItem extends SceneSummary {
  uploaded?: boolean
  filename?: string | null
  /** Set on each storey scene of an uploaded building. */
  building?: SceneBuildingRef | null
}

const MB = 1024 * 1024

/** The file types Luna reads, with a short plain-English hint and the size limit. */
export const FORMATS: { source: UploadSource; label: string; hint: string; maxBytes: number }[] = [
  { source: 'csv', label: 'CSV', hint: 'one row per element', maxBytes: 5 * MB },
  { source: 'json', label: 'JSON', hint: 'Luna scene file', maxBytes: 5 * MB },
  { source: 'ifc', label: 'IFC', hint: 'BIM model from Revit, ArchiCAD, Tekla', maxBytes: 60 * MB },
  { source: 'pdf', label: 'PDF', hint: 'element schedule table', maxBytes: 20 * MB },
]

export const ACCEPT = '.csv,.json,.ifc,.pdf'

/** "office.CSV" -> "csv"; null when Luna cannot read that kind of file. */
export function sourceOf(filename: string): UploadSource | null {
  const ext = filename.toLowerCase().split('.').pop() ?? ''
  return FORMATS.some((f) => f.source === ext) ? (ext as UploadSource) : null
}

/** 1234 -> "1.2 KB", 5242880 -> "5 MB". */
export function formatBytes(n: number): string {
  if (!Number.isFinite(n) || n < 0) return ''
  if (n < 1024) return `${n} B`
  if (n < MB) return `${(n / 1024).toFixed(n < 10 * 1024 ? 1 : 0)} KB`
  const mb = n / MB
  return `${mb.toFixed(mb < 10 && mb % 1 !== 0 ? 1 : 0)} MB`
}

/** Checks the file before sending it. Returns a message for the user, or null when it is fine. */
export function checkFile(file: File): string | null {
  const source = sourceOf(file.name)
  if (!source) return `Luna cannot read “${file.name}”. Choose a .csv, .json, .ifc or .pdf file.`
  const format = FORMATS.find((f) => f.source === source)!
  if (file.size === 0) return `“${file.name}” is empty.`
  if (file.size > format.maxBytes) {
    return `“${file.name}” is ${formatBytes(file.size)}. ${format.label} files can be up to ${formatBytes(format.maxBytes)}.`
  }
  return null
}

/** Reads a file as base64 (without the "data:...;base64," prefix). */
export function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const url = String(reader.result ?? '')
      const comma = url.indexOf(',')
      resolve(comma >= 0 ? url.slice(comma + 1) : url)
    }
    reader.onerror = () => reject(new Error(`Could not read “${file.name}” from your computer.`))
    reader.readAsDataURL(file)
  })
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

function messageOf(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail) return detail
  if (isObject(detail) && typeof detail.message === 'string' && detail.message) return detail.message
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => (isObject(d) && typeof d.msg === 'string' ? d.msg : JSON.stringify(d))).join('; ')
  }
  return fallback
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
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
    const fallback =
      res.status === 413
        ? 'This file is too big for Luna. CSV and JSON files can be up to 5 MB, PDF 20 MB and IFC 60 MB.'
        : res.status === 404 && /^not found$/i.test(messageOf(detail, '').trim())
          ? 'This Luna server does not accept uploads yet.'
          : `${res.status} ${res.statusText || 'request failed'}`
    const msg = messageOf(detail, fallback)
    throw new ApiError(res.status, res.status === 404 && /^not found$/i.test(msg.trim()) ? fallback : msg, detail)
  }
  return body as T
}

const seg = encodeURIComponent

/** Built-in scenes and uploads, with the `uploaded` and `filename` fields. */
export const listAllScenes = () => listScenes() as Promise<SceneListItem[]>

/** Import a model file. The server finds the clashes and stores it as a new scene (U01, U02…). */
export const uploadModel = (filename: string, contentBase64: string) =>
  call<UploadResult>('/api/uploads', { method: 'POST', body: JSON.stringify({ filename, content_base64: contentBase64 }) })

/** An uploaded building: its storeys with their scene ids and clash counts. */
export const getBuilding = (id: string) => call<BuildingInfo>(`/api/buildings/${seg(id)}`)

/** Remove an uploaded scene, or a whole building (all its storeys) by the building id. */
export const deleteUpload = (id: string) => call<{ ok: boolean }>(`/api/uploads/${seg(id)}`, { method: 'DELETE' })

export const listSamples = () => call<SampleFile[]>('/api/samples')

/** Import one of Luna's sample files on the server (same result as uploading it). */
export const openSample = (name: string) => call<UploadResult>(`/api/samples/${seg(name)}/open`, { method: 'POST' })

/** A sample file read as a view-only scene (with its clashes); nothing is stored on the server. */
export const getSampleScene = (name: string) => call<Scene>(`/api/samples/${seg(name)}/scene`)

/** URL that downloads a sample file. */
export const sampleUrl = (name: string) => `/api/samples/${seg(name)}`

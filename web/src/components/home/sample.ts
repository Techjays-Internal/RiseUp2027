// The sample file the Home page shows live. It is read from the server's sample files (GET /api/samples),
// never from the built-in test scenes the evals use.

import { ApiError, getScene } from '../../api'
import type { Scene } from '../../types'
import { getSampleScene, listSamples, openSample, type SampleFile } from '../workspace/upload-api'

/**
 * The samples the Home page prefers, in order: the hero shows the whole multi-storey building when the server
 * has it; the sandbox needs a single-floor model. The first other sample file is the fallback.
 */
const HERO_SAMPLES = ['full-building.json', 'office-level3.csv']
const SANDBOX_SAMPLES = ['office-level3.csv']
const uploadKey = (name: string) => `luna.home.sampleUpload.${name}`

export interface HomeSample {
  /** The sample's file name, e.g. "office-level3.csv". */
  name: string
  /** Its title from GET /api/samples (falls back to the scene title). */
  title: string
  /** The view-only scene read from the file, with its clashes. */
  scene: Scene
}

let listing: Promise<SampleFile[]> | null = null
const listOnce = () => (listing ??= listSamples().catch((): SampleFile[] => { listing = null; return [] }))

async function fetchSample(preferred: string[]): Promise<HomeSample> {
  const list = await listOnce()
  // Ask only for preferred files the server lists (or all of them when the list itself failed).
  const names = list.length ? preferred.filter((n) => list.some((s) => s.name === n)) : preferred
  let lastError: unknown = new Error('This server has no sample files.')
  for (const name of [...names, ...list.map((s) => s.name).filter((n) => !names.includes(n)).slice(0, 1)]) {
    try {
      const scene = await getSampleScene(name)
      return { name, title: list.find((s) => s.name === name)?.title || scene.title, scene }
    } catch (e) {
      lastError = e
    }
  }
  throw lastError
}

/** Shares one request per loader and forgets a failure, so the next mount retries. */
function cached(preferred: string[]): () => Promise<HomeSample> {
  let pending: Promise<HomeSample> | null = null
  return () => {
    if (!pending) {
      const p = fetchSample(preferred)
      p.catch(() => {
        if (pending === p) pending = null
      })
      pending = p
    }
    return pending
  }
}

/** Stable loader for the hero's sample (the whole building when the server has it). */
export const loadHeroSample = cached(HERO_SAMPLES)
/** Stable loader for the sandbox's single-floor sample. */
export const loadSandboxSample = cached(SANDBOX_SAMPLES)

function readUploadId(name: string): string | null {
  try {
    return sessionStorage.getItem(uploadKey(name))
  } catch {
    return null
  }
}

function writeUploadId(name: string, id: string): void {
  try {
    sessionStorage.setItem(uploadKey(name), id)
  } catch {
    /* storage blocked */
  }
}

async function openOnce(name: string): Promise<Scene> {
  const id = readUploadId(name)
  if (id) {
    try {
      const s = await getScene(id)
      // Reuse it only while it is still the untouched sample.
      if (s.applied.length === 0) return s
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e
    }
  }
  const r = await openSample(name)
  writeUploadId(name, r.id)
  return getScene(r.id)
}

const opening = new Map<string, Promise<Scene>>()

/**
 * The sample imported as the user's upload (POST /api/samples/{name}/open), at most once per browser session:
 * the upload made earlier in this session is reused while it exists and has no applied fixes.
 * Concurrent callers share one request.
 */
export function ensureSampleUpload(name: string): Promise<Scene> {
  const cur = opening.get(name)
  if (cur) return cur
  const p = openOnce(name)
  opening.set(name, p)
  // Settled either way: the next call re-checks the stored id (the upload may have been removed or changed).
  void p.then(
    () => opening.delete(name),
    () => opening.delete(name),
  )
  return p
}

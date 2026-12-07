// Small hooks shared by the Home page sections.

import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { ApiError } from '../../api'

/** True while the media query matches; follows changes live. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const mql = window.matchMedia(query)
      mql.addEventListener('change', onChange)
      return () => mql.removeEventListener('change', onChange)
    },
    [query],
  )
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false,
  )
}

export const usePrefersReducedMotion = () => useMediaQuery('(prefers-reduced-motion: reduce)')

export type Async<T> =
  | { status: 'loading' }
  | { status: 'ok'; data: T }
  | { status: 'error'; error: Error }

/** Run `load` once on mount (pass a stable, module-level function) and track its state. */
export function useApi<T>(load: () => Promise<T>): Async<T> {
  const [state, setState] = useState<Async<T>>({ status: 'loading' })
  useEffect(() => {
    let live = true
    load().then(
      (data) => {
        if (live) setState({ status: 'ok', data })
      },
      (err: unknown) => {
        if (live) setState({ status: 'error', error: err instanceof Error ? err : new Error(String(err)) })
      },
    )
    return () => {
      live = false
    }
  }, [load])
  return state
}

/** A short, calm message for a failed request. `what` names the data, e.g. "eval results". */
export function friendlyError(err: Error, what: string): string {
  if (err instanceof ApiError) {
    if (err.status === 404 || err.status === 405) return `This server does not serve ${what} yet.`
    if (err.status === 0 || err.status >= 502) return 'Cannot reach the Luna server. Start it (luna web), then reload.'
  }
  return err.message || `Could not load ${what}.`
}

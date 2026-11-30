import { useEffect, useRef } from 'react'

/** Calls `fn` now and then every `intervalMs` while `enabled` is true. */
export function usePolling(fn, intervalMs, enabled = true) {
  const fnRef = useRef(fn)
  useEffect(() => {
    fnRef.current = fn
  })

  useEffect(() => {
    if (!enabled) return undefined
    let cancelled = false
    let timer

    const tick = async () => {
      try {
        await fnRef.current()
      } finally {
        if (!cancelled) timer = setTimeout(tick, intervalMs)
      }
    }
    tick()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [intervalMs, enabled])
}

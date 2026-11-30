import { useEffect, useRef } from 'react'
import { API_BASE } from '../constants'

const TERMINAL = new Set(['run_completed', 'run_failed'])

/**
 * Subscribe to a Server-Sent Events stream (same-origin, so the session cookie is sent).
 * EventSource reconnects by itself and resumes with Last-Event-ID; the stream closes after
 * the run's terminal event. `onEvent` receives each parsed event.
 */
export function useEventStream(path, onEvent, enabled = true) {
  const handler = useRef(onEvent)
  useEffect(() => {
    handler.current = onEvent
  })

  useEffect(() => {
    if (!path || !enabled) return undefined
    const source = new EventSource(`${API_BASE}${path}`)
    source.addEventListener('procurement', (e) => {
      const event = JSON.parse(e.data)
      handler.current(event)
      if (TERMINAL.has(event.type)) source.close()
    })
    return () => source.close()
  }, [path, enabled])
}

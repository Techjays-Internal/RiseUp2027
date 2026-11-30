import { useState } from 'react'
import { HEALTH_POLL_MS } from '../constants'
import { getHealth } from '../services/healthService'
import { usePolling } from './usePolling'

export function useHealth() {
  const [health, setHealth] = useState(null)
  const [reachable, setReachable] = useState(true)

  usePolling(async () => {
    try {
      setHealth(await getHealth())
      setReachable(true)
    } catch {
      setReachable(false)
    }
  }, HEALTH_POLL_MS)

  return { health, reachable }
}

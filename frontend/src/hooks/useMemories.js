import { useEffect, useState } from 'react'
import { deleteMemory, listMemories } from '../services/memoryService'

/** Long-term memories saved by the agents, with delete. */
export function useMemories() {
  const [memories, setMemories] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let ignore = false
    listMemories()
      .then((m) => !ignore && setMemories(m))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  const remove = async (id) => {
    const before = memories
    setMemories((m) => m.filter((x) => x.id !== id)) // optimistic
    try {
      await deleteMemory(id)
    } catch (e) {
      setMemories(before)
      setError(e.message)
    }
  }

  return { memories, error, remove }
}

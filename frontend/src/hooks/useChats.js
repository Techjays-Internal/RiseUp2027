import { useCallback, useEffect, useState } from 'react'
import { deleteChat, listChats } from '../services/chatService'

/** The user's chat sessions for the sidebar (newest first). */
export function useChats() {
  const [sessions, setSessions] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let ignore = false
    listChats()
      .then((list) => !ignore && setSessions(list))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  /** Insert or update a session and move it to the top. */
  const upsert = useCallback((summary) => {
    setSessions((list) => [summary, ...(list || []).filter((s) => s.id !== summary.id)])
  }, [])

  /** Update fields in place without reordering (e.g. rename). */
  const patch = useCallback((id, fields) => {
    setSessions((list) => (list || []).map((s) => (s.id === id ? { ...s, ...fields } : s)))
  }, [])

  const remove = useCallback(async (id) => {
    await deleteChat(id)
    setSessions((list) => (list || []).filter((s) => s.id !== id))
  }, [])

  return { sessions, error, upsert, patch, remove }
}

import { useEffect, useRef, useState } from 'react'
import { createChat, getChat, getStarterSuggestions, sendChatMessage, updateChat } from '../services/chatService'

const DRAFT = { id: null, title: 'New chat', files: [], purchase_lists: [], messages: [], suggestions: [] }

/**
 * One conversation. `sessionId === undefined` is a draft "new chat": attachments are
 * kept locally and the session is created on the first message (`onCreated` lets the
 * page update the URL and sidebar).
 */
export function useChatSession(sessionId, { initialFileIds = [], allFiles = [], onCreated, onUpdated } = {}) {
  const [chat, setChat] = useState(DRAFT)
  const [draftFileIds, setDraftFileIds] = useState(initialFileIds)
  const [draftLists, setDraftLists] = useState([]) // purchase list objects attached to a draft
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)
  const createdHere = useRef(null) // don't refetch a session we just created

  // Load the session (or the draft's starter suggestions).
  useEffect(() => {
    let ignore = false
    if (!sessionId) {
      getStarterSuggestions()
        .then((s) => !ignore && setChat({ ...DRAFT, suggestions: s }))
        .catch(() => {})
      return () => {
        ignore = true
      }
    }
    if (createdHere.current === sessionId) return undefined
    Promise.resolve()
      .then(() => !ignore && setLoading(true))
      .then(() => getChat(sessionId))
      .then((c) => !ignore && setChat(c))
      .catch((e) => !ignore && setError(e.message))
      .finally(() => !ignore && setLoading(false))
    return () => {
      ignore = true
    }
  }, [sessionId])

  // Draft attachments are file objects resolved from the user's file list.
  const draftFiles = draftFileIds
    .map((id) => allFiles.find((f) => f.id === id))
    .filter(Boolean)
    .map((f) => ({ id: f.id, filename: f.filename, start_date: f.start_date, end_date: f.end_date, item_count: f.item_count }))
  const files = sessionId ? chat.files : draftFiles
  const purchaseLists = sessionId ? chat.purchase_lists || [] : draftLists

  const setFiles = async (ids) => {
    setError(null)
    if (!sessionId) {
      setDraftFileIds(ids)
      return
    }
    try {
      const updated = await updateChat(sessionId, { datasetIds: ids })
      setChat(updated)
      onUpdated?.(updated)
    } catch (e) {
      setError(e.message)
    }
  }

  /** Attach / detach purchase lists. `lists` = full list objects (new uploads included). */
  const setPurchaseLists = async (lists) => {
    setError(null)
    if (!sessionId) {
      setDraftLists(lists)
      return
    }
    try {
      const updated = await updateChat(sessionId, { purchaseListIds: lists.map((l) => l.id) })
      setChat(updated)
      onUpdated?.(updated)
    } catch (e) {
      setError(e.message)
    }
  }

  const rename = async (title) => {
    if (!sessionId) return
    const updated = await updateChat(sessionId, { title })
    setChat(updated)
    onUpdated?.(updated)
  }

  const send = async (content) => {
    if (sending) return content
    setSending(true)
    setError(null)
    const pending = { role: 'user', content, at: new Date().toISOString(), pending: true }
    setChat((c) => ({ ...c, messages: [...c.messages, pending] }))
    try {
      let id = sessionId
      if (!id) {
        const created = await createChat(draftFileIds, draftLists.map((l) => l.id))
        id = created.id
        createdHere.current = id
        setChat((c) => ({ ...created, messages: c.messages }))
        onCreated?.(created)
      }
      const { reply, title } = await sendChatMessage(id, content)
      setChat((c) => ({ ...c, title, messages: [...c.messages.map((m) => ({ ...m, pending: false })), reply] }))
      onUpdated?.({ id, title, updated_at: reply.at, bump: true })
      return null
    } catch (e) {
      setChat((c) => ({ ...c, messages: c.messages.filter((m) => !m.pending) }))
      setError(e.message)
      return content // put the text back in the composer
    } finally {
      setSending(false)
    }
  }

  return { chat, files, purchaseLists, loading, sending, error, send, setFiles, setPurchaseLists, rename }
}

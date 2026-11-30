import { History } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import ChatConversation from '../components/chat/ChatConversation.jsx'
import ChatSidebar from '../components/chat/ChatSidebar.jsx'
import Alert from '../components/ui/Alert.jsx'
import { ROUTES } from '../constants'
import { useChats } from '../hooks/useChats'
import { listDatasets } from '../services/datasetService'
import { updateChat } from '../services/chatService'
import { cn } from '../utils/cn'

let draftCounter = 0
const nextDraftKey = () => `draft-${++draftCounter}`

export default function ChatPage() {
  const { sessionId } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { sessions, error, upsert, patch, remove } = useChats()
  const [allFiles, setAllFiles] = useState([])
  const [showList, setShowList] = useState(false) // mobile

  // A draft keeps the same React key when it becomes a real session, so the
  // conversation (and its pending message) isn't remounted mid-send.
  const [draftKey, setDraftKey] = useState(nextDraftKey)
  const [aliases, setAliases] = useState({})
  const convKey = sessionId ? (aliases[sessionId] ?? sessionId) : draftKey

  const fileParam = params.get('file')
  const initialFileIds = fileParam ? [fileParam] : []

  useEffect(() => {
    let ignore = false
    listDatasets(50)
      .then((list) => !ignore && setAllFiles(list.filter((f) => (f.status || 'ready') === 'ready')))
      .catch(() => {})
    return () => {
      ignore = true
    }
  }, [])

  const openChat = (id) => {
    setShowList(false)
    navigate(`${ROUTES.chat}/${id}`)
  }

  const newChat = () => {
    setShowList(false)
    setDraftKey(nextDraftKey())
    navigate(ROUTES.chat)
  }

  const handleCreated = (created) => {
    setAliases((a) => ({ ...a, [created.id]: draftKey }))
    upsert({
      id: created.id,
      title: created.title,
      dataset_ids: created.files.map((f) => f.id),
      created_at: created.created_at,
      updated_at: created.updated_at,
      message_count: 0,
    })
    navigate(`${ROUTES.chat}/${created.id}`, { replace: true })
  }

  const handleUpdated = (u) => {
    const existing = sessions?.find((s) => s.id === u.id)
    const fields = {
      ...(u.title && { title: u.title }),
      ...(u.files && { dataset_ids: u.files.map((f) => f.id) }),
      ...(u.updated_at && { updated_at: u.updated_at }),
    }
    if (u.bump && existing) upsert({ ...existing, ...fields, message_count: existing.message_count + 2 })
    else patch(u.id, fields)
  }

  const handleRename = async (id, title) => {
    await updateChat(id, { title })
    patch(id, { title })
  }

  const handleDelete = async (id) => {
    await remove(id)
    if (id === sessionId) newChat()
  }

  return (
    <div className="-mx-4 -my-6 flex h-[calc(100dvh-4rem)] overflow-hidden border-zinc-200 bg-white sm:-mx-6 lg:-my-8">
      <ChatSidebar
        sessions={sessions}
        activeId={sessionId}
        onNew={newChat}
        onOpen={openChat}
        onRename={handleRename}
        onDelete={handleDelete}
        className={cn('w-72 shrink-0', showList ? 'flex' : 'hidden md:flex')}
      />

      <div className={cn('min-w-0 flex-1 flex-col', showList ? 'hidden md:flex' : 'flex')}>
        <button
          type="button"
          onClick={() => setShowList(true)}
          className="flex items-center gap-2 border-b border-zinc-100 px-4 py-2 text-xs font-medium text-zinc-600 md:hidden"
        >
          <History className="h-4 w-4" /> All chats
        </button>
        {error && (
          <div className="p-4">
            <Alert>{error}</Alert>
          </div>
        )}
        <ChatConversation
          key={convKey}
          sessionId={sessionId}
          initialFileIds={initialFileIds}
          allFiles={allFiles}
          onCreated={handleCreated}
          onUpdated={handleUpdated}
        />
      </div>
    </div>
  )
}

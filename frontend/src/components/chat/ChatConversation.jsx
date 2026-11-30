import { Bot } from 'lucide-react'
import { APP_NAME } from '../../constants'
import { useAuth } from '../../context/AuthContext.jsx'
import { useChatSession } from '../../hooks/useChatSession'
import Alert from '../ui/Alert.jsx'
import Spinner from '../ui/Spinner.jsx'
import AttachmentBar from './AttachmentBar.jsx'
import PurchaseListAttach from './PurchaseListAttach.jsx'
import ChatComposer from './ChatComposer.jsx'
import ChatMessages from './ChatMessages.jsx'
import SuggestionChips from './SuggestionChips.jsx'

export default function ChatConversation({ sessionId, initialFileIds, allFiles, onCreated, onUpdated }) {
  const { user, profile } = useAuth()
  const { chat, files, purchaseLists, loading, sending, error, send, setFiles, setPurchaseLists } = useChatSession(sessionId, {
    initialFileIds,
    allFiles,
    onCreated,
    onUpdated,
  })
  const firstName = profile?.owner_name?.split(' ')[0]

  const intro = (
    <div className="mx-auto flex h-full max-w-lg flex-col items-center justify-center px-4 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-zinc-900 text-white">
        <Bot className="h-6 w-6" />
      </span>
      <h2 className="mt-4 text-lg font-semibold text-zinc-900">
        {firstName ? `How can I help, ${firstName}?` : `Ask the ${APP_NAME} assistant`}
      </h2>
      <p className="mt-1 mb-6 text-sm text-zinc-500">
        {purchaseLists.length
          ? 'Ask me to buy your purchase list — I’ll get quotes from every seller’s agent and order the cheapest mix.'
          : files.length
            ? `I'll answer from ${files.length === 1 ? files[0].filename : `${files.length} attached files`}.`
            : 'Attach sales files for analysis, or a purchase list to buy at the lowest price — or just ask.'}
      </p>
      <SuggestionChips suggestions={chat.suggestions} onPick={send} disabled={sending} />
    </div>
  )

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-white">
      <header className="border-b border-zinc-100 px-5 py-3">
        <h1 className="truncate text-sm font-semibold text-zinc-900">{chat.title}</h1>
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <AttachmentBar files={files} allFiles={allFiles} onChange={setFiles} disabled={sending} />
          <PurchaseListAttach lists={purchaseLists} onChange={setPurchaseLists} disabled={sending} />
        </div>
      </header>

      {error && (
        <div className="px-5 pt-3">
          <Alert>{error}</Alert>
        </div>
      )}

      {loading ? (
        <div className="flex flex-1 items-center justify-center">
          <Spinner />
        </div>
      ) : (
        <ChatMessages
          messages={chat.messages}
          typing={sending}
          userName={profile?.owner_name || user?.email}
          empty={intro}
          className="mx-auto w-full max-w-3xl"
        />
      )}

      <div className="mx-auto w-full max-w-3xl">
        <ChatComposer
          onSend={send}
          busy={sending}
          placeholder={files.length ? 'Ask about your attached files…' : 'Message the assistant…'}
        />
      </div>
    </section>
  )
}

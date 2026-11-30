import { useEffect, useState } from 'react'
import { sendOnboardingMessage, startOnboarding } from '../services/onboardingService'

/**
 * Runs an onboarding conversation.
 * `restart` starts a fresh session (used for "Edit profile"); otherwise an open one is resumed.
 * `onProfile` is called whenever the agent saves something.
 */
export function useOnboardingChat({ restart = false, onProfile }) {
  const [session, setSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [complete, setComplete] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    let ignore = false
    startOnboarding(restart)
      .then((s) => {
        if (ignore) return
        setSession(s)
        setMessages(s.messages)
        setComplete(s.complete)
        if (s.profile) onProfile?.(s.profile)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
    // Start once per mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const send = async (text) => {
    const content = text.trim()
    if (!content || !session || sending) return
    setSending(true)
    setError(null)
    // Show the owner's message right away; the agent's reply takes a few seconds.
    setMessages((m) => [...m, { role: 'user', content, at: new Date().toISOString(), pending: true }])
    try {
      const turn = await sendOnboardingMessage(session.id, content)
      setMessages((m) => [...m.map((x) => ({ ...x, pending: false })), turn.reply])
      setComplete(turn.complete)
      if (turn.profile) onProfile?.(turn.profile)
    } catch (e) {
      setMessages((m) => m.filter((x) => !x.pending))
      setError(e.message)
      return content // let the input restore the text
    } finally {
      setSending(false)
    }
    return null
  }

  return { ready: Boolean(session), messages, complete, sending, error, send }
}

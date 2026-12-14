import { useEffect, useRef, useState } from 'react'
import { askAssistant } from '../services/api'

let nextId = 1

/**
 * Chat UI for the shopping assistant. Replies exist only if the backend sends them: if the endpoint is
 * unavailable the thread shows the error (with Retry). The page never writes a reply itself.
 */
function AssistantPage() {
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef(null)

  useEffect(() => {
    if (end.current && end.current.scrollIntoView) end.current.scrollIntoView({ block: 'end' })
  }, [messages])

  const send = async (message) => {
    setBusy(true)
    setMessages((m) => m.filter((x) => x.role !== 'error'))
    try {
      const reply = await askAssistant(message)
      setMessages((m) => [...m, { id: nextId++, role: 'assistant', text: reply.reply }])
    } catch (err) {
      setMessages((m) => [...m, { id: nextId++, role: 'error', text: err.message, retry: message }])
    } finally {
      setBusy(false)
    }
  }

  const submit = (e) => {
    e.preventDefault()
    const trimmed = text.trim()
    if (!trimmed || busy) return
    setMessages((m) => [...m, { id: nextId++, role: 'user', text: trimmed }])
    setText('')
    send(trimmed)
  }

  return (
    <div className="container py-4" style={{ maxWidth: '48rem' }}>
      <h1 className="h3">Shopping Assistant</h1>
      <p className="text-muted small">Ask about products and prices. Answers come from the backend assistant only.</p>

      <div className="sc-panel">
        <div className="sc-chat-log d-flex flex-column gap-2 mb-3" role="log" aria-live="polite" aria-label="Conversation">
          {messages.length === 0 && <p className="text-muted small my-auto text-center">No messages yet.</p>}
          {messages.map((m) => (
            <div key={m.id} className={`sc-bubble ${m.role === 'user' ? 'sc-bubble-user' : m.role === 'error' ? 'sc-bubble-system' : 'bg-light'}`}>
              {m.text}
              {m.role === 'error' && (
                <div><button type="button" className="btn btn-outline-danger btn-sm mt-2" onClick={() => send(m.retry)} disabled={busy}>Try again</button></div>
              )}
            </div>
          ))}
          <div ref={end} />
        </div>
        <form className="d-flex gap-2" onSubmit={submit}>
          <input type="text" className="form-control" placeholder="Ask about a product..." aria-label="Message" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />
          <button type="submit" className="btn btn-forest" disabled={!text.trim() || busy}>{busy ? 'Sending...' : 'Send'}</button>
        </form>
      </div>
    </div>
  )
}

export default AssistantPage

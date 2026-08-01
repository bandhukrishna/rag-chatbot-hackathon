import { useEffect, useMemo, useRef, useState } from 'react'
import { fetchHealth, fetchDocuments, streamChat } from './api.js'
import HealthIndicator from './components/HealthIndicator.jsx'
import MessageBubble from './components/MessageBubble.jsx'
import RetrievalPanel from './components/RetrievalPanel.jsx'

const STORAGE_KEY = 'rag-chat-history-v1'

function loadHistory() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || []
  } catch {
    return []
  }
}

function makeSession() {
  return {
    id: `s-${Date.now()}`,
    title: 'New chat',
    messages: [],
    createdAt: new Date().toISOString(),
  }
}

export default function App() {
  const [sessions, setSessions] = useState(loadHistory)
  const [activeId, setActiveId] = useState(null)
  const [health, setHealth] = useState(null)
  const [documents, setDocuments] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [showPanel, setShowPanel] = useState(true)
  const [error, setError] = useState(null)
  const bottomRef = useRef(null)

  const active = useMemo(
    () => sessions.find((s) => s.id === activeId) || null,
    [sessions, activeId],
  )

  // Persist history.
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(sessions))
  }, [sessions])

  // Initial health + docs fetch.
  useEffect(() => {
    refreshHealth()
    refreshDocuments()
    const timer = setInterval(refreshHealth, 15000)
    return () => clearInterval(timer)
  }, [])

  // Auto-scroll on message changes.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [active?.messages, active?.messages?.[active?.messages?.length - 1]?.content])

  function refreshHealth() {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: 'offline' }))
  }

  function refreshDocuments() {
    fetchDocuments().then(setDocuments).catch(() => setDocuments([]))
  }

  function updateActive(updater) {
    setSessions((prev) =>
      prev.map((s) => (s.id === activeId ? updater(s) : s)),
    )
  }

  function newChat() {
    const s = makeSession()
    setSessions((prev) => [s, ...prev])
    setActiveId(s.id)
    setInput('')
    setError(null)
  }

  function selectChat(id) {
    setActiveId(id)
    setError(null)
  }

  function deleteChat(id) {
    setSessions((prev) => prev.filter((s) => s.id !== id))
    if (activeId === id) setActiveId(null)
  }

  async function sendMessage(e, forcedText) {
    e?.preventDefault()
    const text = (forcedText ?? input).trim()
    if (!text || busy) return

    // Ensure there's an active session.
    let session = active
    if (!session) {
      session = makeSession()
      setSessions((prev) => [session, ...prev])
      setActiveId(session.id)
    }
    const sessionId = session.id

    const history = session.messages.map((m) => ({ role: m.role, content: m.content }))
    setInput('')
    setError(null)
    setBusy(true)

    // Add the user message and a placeholder assistant message.
    const addMsg = (role, content, extra = {}) => {
      setSessions((prev) =>
        prev.map((s) => {
          if (s.id !== sessionId) return s
          const messages = [...s.messages]
          if (role === 'user') messages.push({ id: `u-${Date.now()}`, role, content })
          else messages.push({ id: `a-${Date.now()}`, role, content, ...extra })
          const title = s.title === 'New chat' ? text.slice(0, 42) : s.title
          return { ...s, messages, title }
        }),
      )
    }
    addMsg('user', text)
    addMsg('assistant', '', { streaming: true })

    const setLastAssistant = (updater) => {
      setSessions((prev) =>
        prev.map((s) => {
          if (s.id !== sessionId) return s
          const messages = s.messages.map((m, i) =>
            i === s.messages.length - 1 ? updater(m) : m,
          )
          return { ...s, messages }
        }),
      )
    }

    await streamChat({
      message: text,
      history,
      onMeta: (meta) => {
        setLastAssistant((m) => ({
          ...m,
          citations: meta.citations || [],
          sources: meta.sources || [],
          retrieved: meta.retrieved || [],
        }))
      },
      onToken: (token) => {
        setLastAssistant((m) => ({ ...m, content: (m.content || '') + token }))
      },
      onDone: (data) => {
        setLastAssistant((m) => ({
          ...m,
          streaming: false,
          elapsedSeconds: data.elapsed_seconds ?? null,
        }))
        setBusy(false)
      },
      onError: (err) => {
        setBusy(false)
        setError('Failed to reach the backend. Is it running?')
        setLastAssistant((m) => ({
          ...m,
          streaming: false,
          content: m.content || '⚠ Error: could not contact the chat backend.',
        }))
        console.error(err)
      },
    })
  }

  const starterPrompts = [
    'Summarize the key ideas in Atomic Habits.',
    'What does "The 7 Habits" say about proactivity?',
    'What are the main themes of Man\'s Search for Meaning?',
    'What did the 50 years of solar system exploration reveal?',
  ]

  return (
    <div className="flex h-full">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-950/60 flex flex-col">
        <div className="p-3 border-b border-slate-800">
          <button
            onClick={newChat}
            className="w-full flex items-center justify-center gap-2 bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium rounded-lg py-2 transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2.5" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
            </svg>
            New chat
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-2 space-y-1">
          {sessions.length === 0 && (
            <p className="text-xs text-slate-600 text-center mt-6">No conversations yet</p>
          )}
          {sessions.map((s) => (
            <div
              key={s.id}
              onClick={() => selectChat(s.id)}
              className={`group flex items-center gap-2 rounded-lg px-3 py-2 cursor-pointer text-sm ${
                s.id === activeId ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:bg-slate-900'
              }`}
            >
              <svg className="w-4 h-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
              </svg>
              <span className="truncate flex-1">{s.title}</span>
              <button
                onClick={(ev) => {
                  ev.stopPropagation()
                  deleteChat(s.id)
                }}
                className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-red-400 transition-opacity"
                title="Delete chat"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-800 text-[11px] text-slate-500">
          {documents.length} document(s) indexed ·{' '}
          {documents.reduce((a, d) => a + d.chunk_count, 0)} chunks
        </div>
      </aside>

      {/* Main area */}
      <main className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <header className="flex items-center justify-between gap-4 px-5 py-3 border-b border-slate-800 bg-slate-950/40 backdrop-blur">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-sky-500 to-cyan-500 flex items-center justify-center text-white">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
              </svg>
            </div>
            <div>
              <h1 className="text-sm font-semibold text-slate-100">RAG Chatbot</h1>
              <p className="text-[11px] text-slate-500">Grounded answers over local PDFs</p>
            </div>
          </div>

          <HealthIndicator health={health} />

          <button
            onClick={() => setShowPanel((v) => !v)}
            className="text-xs text-slate-400 hover:text-sky-300 border border-slate-700 rounded-lg px-3 py-1.5 transition-colors"
            title="Toggle retrieval panel"
          >
            {showPanel ? 'Hide panel' : 'Show panel'}
          </button>
        </header>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-5 py-6">
          <div className="max-w-3xl mx-auto space-y-6">
            {(!active || active.messages.length === 0) && (
              <div className="text-center mt-10">
                <div className="text-4xl mb-3">📚</div>
                <h2 className="text-lg font-semibold text-slate-200 mb-1">
                  Ask anything about your documents
                </h2>
                <p className="text-sm text-slate-500 mb-6">
                  The bot answers from retrieved PDF content with citations.
                </p>
                <div className="grid sm:grid-cols-2 gap-2 max-w-lg mx-auto">
                  {starterPrompts.map((p) => (
                    <button
                      key={p}
                      onClick={() => sendMessage(null, p)}
                      className="text-left text-xs text-slate-300 bg-slate-900/60 border border-slate-800 rounded-xl px-3 py-2.5 hover:border-sky-500/40 hover:text-sky-200 transition-colors"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {active?.messages.map((m) => (
              <MessageBubble key={m.id} message={m} />
            ))}
            <div ref={bottomRef} />
          </div>
        </div>

        {/* Input */}
        <div className="px-5 pb-4">
          <form onSubmit={sendMessage} className="max-w-3xl mx-auto">
            {error && (
              <div className="mb-2 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                {error}
              </div>
            )}
            <div className="flex items-end gap-2 bg-slate-900 border border-slate-700 rounded-2xl p-2 focus-within:border-sky-500/60 transition-colors">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    sendMessage()
                  }
                }}
                rows={1}
                placeholder="Ask about your PDFs… (Enter to send, Shift+Enter for newline)"
                className="flex-1 bg-transparent resize-none outline-none text-sm text-slate-100 placeholder:text-slate-500 px-2 py-1.5 max-h-40"
              />
              <button
                type="submit"
                disabled={busy || !input.trim()}
                className="flex items-center justify-center w-9 h-9 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-40 disabled:cursor-not-allowed text-white transition-colors shrink-0"
                title="Send"
              >
                {busy ? (
                  <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                  </svg>
                ) : (
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 19V5m-7 7l7-7 7 7" />
                  </svg>
                )}
              </button>
            </div>
          </form>
        </div>
      </main>

      {/* Retrieval panel */}
      {showPanel && (
        <aside className="w-80 shrink-0 border-l border-slate-800 bg-slate-950/60 overflow-y-auto p-4">
          <RetrievalPanel
            citations={active?.messages?.at(-1)?.role === 'assistant' ? active.messages.at(-1).citations || [] : []}
            sources={active?.messages?.at(-1)?.role === 'assistant' ? active.messages.at(-1).sources || [] : []}
            documents={documents}
          />
        </aside>
      )}
    </div>
  )
}

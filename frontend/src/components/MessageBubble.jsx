import { useState } from 'react'
import Markdown from './Markdown.jsx'

function SourceChip({ filename, page }) {
  return (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-300 bg-sky-500/10 border border-sky-500/20 rounded-full px-2 py-0.5">
      <svg className="w-3 h-3" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      {filename}
      {page ? ` · p.${page}` : ''}
    </span>
  )
}

export default function MessageBubble({ message }) {
  const [expanded, setExpanded] = useState(false)
  const isUser = message.role === 'user'
  const isStreaming = Boolean(message.streaming)

  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div
        className={`flex items-center justify-center w-8 h-8 rounded-lg shrink-0 text-sm font-bold ${
          isUser ? 'bg-violet-600 text-white' : 'bg-gradient-to-br from-sky-500 to-cyan-500 text-white'
        }`}
      >
        {isUser ? 'You' : 'AI'}
      </div>

      <div className={`max-w-[78%] ${isUser ? 'items-end' : 'items-start'} flex flex-col gap-1.5`}>
        {/* Bubble */}
        <div
          className={`px-4 py-3 rounded-2xl text-sm ${
            isUser
              ? 'bg-violet-600/90 text-white rounded-tr-sm'
              : 'bg-slate-800/80 border border-slate-700/60 rounded-tl-sm'
          }`}
        >
          {isUser ? (
            <div className="whitespace-pre-wrap">{message.content}</div>
          ) : (
            <div className={isStreaming ? 'streaming-caret' : ''}>
              <Markdown text={message.content} />
            </div>
          )}
        </div>

        {/* Sources / citations for assistant answers */}
        {!isUser && message.sources?.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-1">
            {message.sources.slice(0, 5).map((s, i) => (
              <SourceChip key={i} filename={s.filename} page={s.pages?.[0]} />
            ))}
            {message.sources.length > 5 && (
              <span className="text-[11px] text-slate-500">+{message.sources.length - 5} more</span>
            )}
          </div>
        )}

        {/* Citation toggle */}
        {!isUser && message.citations?.length > 0 && (
          <div className="px-1">
            <button
              onClick={() => setExpanded((v) => !v)}
              className="text-[11px] text-slate-400 hover:text-sky-300 transition-colors inline-flex items-center gap-1"
            >
              <svg className="w-3 h-3" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              {expanded ? 'Hide' : 'Show'} {message.citations.length} retrieved source chunk(s)
            </button>

            {expanded && (
              <div className="mt-2 space-y-2">
                {message.citations.map((c, i) => (
                  <div key={i} className="bg-slate-900/70 border border-slate-700/60 rounded-lg p-3">
                    <div className="flex items-center justify-between gap-2 mb-1.5 flex-wrap">
                      <SourceChip filename={c.filename} page={c.page_number} />
                      <span className="text-[11px] text-slate-400 font-mono">
                        score: {typeof c.score === 'number' ? c.score.toFixed(4) : 'n/a'}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed line-clamp-5">
                      {c.text}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Latency */}
        {!isUser && message.elapsedSeconds != null && (
          <div className="px-1 text-[10px] text-slate-500">{(message.elapsedSeconds).toFixed(2)}s</div>
        )}
      </div>
    </div>
  )
}

export default function RetrievalPanel({ citations, sources, documents }) {
  const docs = documents || []
  const retrieved = citations || []
  const srcs = sources || []

  return (
    <div className="flex flex-col gap-4">
      {/* Documents overview */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
          Loaded Documents
        </h3>
        {docs.length === 0 ? (
          <p className="text-xs text-slate-500">No documents indexed yet.</p>
        ) : (
          <ul className="space-y-2">
            {docs.map((d) => (
              <li key={d.document_id} className="flex items-center justify-between gap-2">
                <span className="text-xs text-slate-300 truncate" title={d.filename}>
                  {d.filename}
                </span>
                <span className="text-[10px] text-slate-500 shrink-0 font-mono">
                  {d.chunk_count} chunks
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Sources used in last answer */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
          Last Answer Sources
        </h3>
        {srcs.length === 0 ? (
          <p className="text-xs text-slate-500">Ask a question to see sources.</p>
        ) : (
          <ul className="space-y-1.5">
            {srcs.map((s, i) => (
              <li key={i} className="text-xs text-slate-300">
                <span className="text-sky-400">{s.filename}</span>
                <span className="text-slate-500"> — pages {s.pages.join(', ')}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Retrieved chunks with scores */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
          Retrieved Chunks
        </h3>
        {retrieved.length === 0 ? (
          <p className="text-xs text-slate-500">Top-k retrieval results appear here.</p>
        ) : (
          <div className="space-y-2">
            {retrieved.map((c, i) => {
              const score = typeof c.score === 'number' ? c.score : 0
              const pct = Math.max(4, Math.min(100, Math.round(score * 100)))
              return (
                <div key={i} className="border border-slate-800 rounded-lg overflow-hidden">
                  <div className="flex items-center justify-between gap-2 px-3 py-1.5 bg-slate-800/50">
                    <span className="text-[11px] text-slate-300 truncate">
                      <span className="text-sky-400 font-medium">#{i + 1}</span> {c.filename}
                    </span>
                    <span className="text-[10px] text-slate-400 shrink-0">
                      p.{c.page_number} · {score.toFixed(3)}
                    </span>
                  </div>
                  <div className="h-1 bg-slate-800">
                    <div className="h-1 bg-gradient-to-r from-sky-500 to-cyan-400" style={{ width: `${pct}%` }} />
                  </div>
                  <p className="text-[11px] text-slate-400 px-3 py-2 leading-relaxed line-clamp-4">
                    {c.text}
                  </p>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}

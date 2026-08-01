export default function HealthIndicator({ health }) {
  if (!health) {
    return (
      <div className="flex items-center gap-2 text-xs text-slate-500">
        <span className="w-2 h-2 rounded-full bg-slate-600 animate-pulse" />
        connecting…
      </div>
    )
  }

  const ok = health.status === 'ok'

  return (
    <div className="flex items-center gap-3 text-xs">
      <div className="flex items-center gap-1.5" title={ok ? 'Backend healthy' : 'Backend degraded'}>
        <span className={`w-2 h-2 rounded-full ${ok ? 'bg-emerald-400' : 'bg-amber-400'} ${ok ? '' : 'animate-pulse'}`} />
        <span className="text-slate-400">{ok ? 'API online' : 'degraded'}</span>
      </div>
      <div className="hidden sm:flex items-center gap-1.5 text-slate-500" title="Embedding model">
        <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
        </svg>
        {health.embedding_model ? health.embedding_model.split('/').pop() : '…'}
      </div>
      <div className="flex items-center gap-1.5 text-slate-500" title="LLM provider">
        <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
        </svg>
        {health.llm_provider}{health.llm_model ? ` · ${health.llm_model}` : ''}
      </div>
      <div className="hidden md:flex items-center gap-1.5 text-slate-500">
        <span className="w-2 h-2 rounded-full bg-emerald-400/70" title="OCR available" />
        OCR {health.ocr_available ? 'ready' : 'off'}
      </div>
    </div>
  )
}

const API_BASE = '/api'

async function getJSON(path) {
  const res = await fetch(`${API_BASE}${path}`)
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`)
  return res.json()
}

export function fetchHealth() {
  return getJSON('/health')
}

export function fetchDocuments() {
  return getJSON('/documents')
}

export function fetchMetrics() {
  return getJSON('/metrics')
}

export async function triggerIngest(force = false) {
  const res = await fetch(`${API_BASE}/ingest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ force }),
  })
  if (!res.ok) throw new Error(`ingest failed: ${res.status}`)
  return res.json()
}

/**
 * Stream a chat completion via SSE. Calls onMeta, onToken, onDone callbacks.
 */
export async function streamChat({ message, history, topK, onMeta, onToken, onDone, onError }) {
  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        history,
        top_k: topK || undefined,
      }),
    })
    if (!res.ok || !res.body) {
      throw new Error(`chat failed: ${res.status}`)
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // Split SSE blocks.
      let sep
      while ((sep = buffer.indexOf('\n\n')) !== -1) {
        const raw = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        parseSSEBlock(raw, { onMeta, onToken, onDone })
      }
    }
    // Flush remaining.
    if (buffer.trim()) parseSSEBlock(buffer, { onMeta, onToken, onDone })
  } catch (err) {
    onError?.(err)
  }
}

function parseSSEBlock(raw, handlers) {
  let event = 'message'
  const dataLines = []
  for (const line of raw.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
  }
  if (!dataLines.length) return
  const data = JSON.parse(dataLines.join('\n'))
  if (event === 'meta') handlers.onMeta?.(data)
  else if (event === 'token') handlers.onToken?.(data)
  else if (event === 'answer') handlers.onToken?.(data)
  else if (event === 'done') handlers.onDone?.(data)
  else handlers.onToken?.(data)
}

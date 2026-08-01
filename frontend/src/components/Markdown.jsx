import { useMemo } from 'react'

function escapeHtml(str) {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function inlineMarkdown(text) {
  let html = escapeHtml(text)
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/(^|\s)\*([^*]+)\*/g, '$1<em>$2</em>')
  html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener" class="text-sky-400 underline">$1</a>')
  return html
}

function renderBlocks(text) {
  const lines = text.split('\n')
  const blocks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    // Code fence
    if (line.trim().startsWith('```')) {
      const fence = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        fence.push(lines[i])
        i++
      }
      i++ // skip closing fence
      blocks.push({ type: 'code', content: fence.join('\n') })
      continue
    }

    // Heading
    const heading = line.match(/^(#{1,3})\s+(.*)$/)
    if (heading) {
      blocks.push({ type: `h${heading[1].length}`, content: inlineMarkdown(heading[2]) })
      i++
      continue
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(`<li>${inlineMarkdown(lines[i].replace(/^\s*[-*•]\s+/, ''))}</li>`)
        i++
      }
      blocks.push({ type: 'ul', content: `<ul class="list-disc pl-5">${items.join('')}</ul>` })
      continue
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(`<li>${inlineMarkdown(lines[i].replace(/^\s*\d+\.\s+/, ''))}</li>`)
        i++
      }
      blocks.push({ type: 'ol', content: `<ol class="list-decimal pl-5">${items.join('')}</ol>` })
      continue
    }

    // Blockquote
    if (line.trim().startsWith('>')) {
      const quotes = []
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quotes.push(lines[i].trim().replace(/^>\s?/, ''))
        i++
      }
      blocks.push({
        type: 'quote',
        content: `<blockquote class="border-l-4 border-slate-600 pl-3 text-slate-400">${inlineMarkdown(quotes.join(' '))}</blockquote>`,
      })
      continue
    }

    // Empty line
    if (!line.trim()) {
      i++
      continue
    }

    // Paragraph (accumulate until blank line)
    const para = []
    while (i < lines.length && lines[i].trim() && !lines[i].trim().startsWith('```')) {
      para.push(lines[i])
      i++
    }
    blocks.push({ type: 'p', content: `<p>${inlineMarkdown(para.join(' '))}</p>` })
  }

  return blocks
}

export default function Markdown({ text }) {
  const blocks = useMemo(() => renderBlocks(text || ''), [text])

  return (
    <div className="markdown-body">
      {blocks.map((b, idx) => {
        if (b.type === 'code')
          return (
            <pre key={idx} className="bg-slate-900 border border-slate-700 rounded-lg p-3 my-2 overflow-x-auto text-sm">
              <code>{b.content}</code>
            </pre>
          )
        return <div key={idx} dangerouslySetInnerHTML={{ __html: b.content }} />
      })}
    </div>
  )
}

import type { Citation } from '@/types'

export function safeCitationHref(value?: string | null): string | null {
  if (!value || /[\u0000-\u0020\\]/.test(value)) return null
  if (/^\/news\/[1-9]\d*$/.test(value)) return value
  try {
    const url = new URL(value)
    return ['https:', 'http:'].includes(url.protocol) && url.hostname && !url.username && !url.password ? url.href : null
  } catch { return null }
}
export function validCitations(citations: Citation[] = []) {
  const seen = new Set<number>()
  return citations.filter(citation => {
    if (!citation || !Number.isSafeInteger(citation.index) || citation.index < 1 || seen.has(citation.index) || typeof citation.title !== 'string') return false
    seen.add(citation.index)
    return true
  })
}
export function citationParts(content: string, citations: Citation[] = []) {
  const lookup = new Map(validCitations(citations).map(citation => [citation.index, citation]))
  return content.split(/(\[\d{1,6}\])/g).filter(Boolean).map(text => ({ text, citation: /^\[\d+\]$/.test(text) ? lookup.get(Number(text.slice(1, -1))) : undefined }))
}

export interface AnswerPart {
  text: string
  citation?: Citation
  bold: boolean
}
export type AnswerBlock =
  | { type: 'paragraph' | 'quote'; parts: AnswerPart[] }
  | { type: 'heading'; level: 2 | 3; parts: AnswerPart[] }
  | { type: 'list'; ordered: boolean; start: number; items: AnswerPart[][] }
  | { type: 'table'; headers: AnswerPart[][]; rows: AnswerPart[][][] }

// This is deliberately not a general Markdown/HTML renderer. All output text
// still goes through Vue interpolation; only tool-backed citations are links.
export function answerParts(content: string, citations: Citation[] = []): AnswerPart[] {
  return content.split(/(\*\*[^*\n]+\*\*)/g).filter(Boolean).flatMap(text => {
    const bold = text.startsWith('**') && text.endsWith('**') && text.length > 4
    return citationParts(bold ? text.slice(2, -2) : text, citations).map(part => ({ ...part, bold }))
  })
}

// Optional outer pipes; only escaped pipes/backslashes are unescaped in cells.
function tableCells(line: string): string[] | null {
  const text = line.trim(), cells: string[] = []
  let cell = '', hasPipe = false
  for (let i = 0; i < text.length; i++) {
    const char = text[i]!
    if (char === '\\' && (text[i + 1] === '|' || text[i + 1] === '\\')) {
      cell += text[++i]!
    } else if (char === '|') {
      cells.push(cell.trim()); cell = ''; hasPipe = true
    } else cell += char
  }
  if (!hasPipe) return null
  cells.push(cell.trim())
  if (text.startsWith('|')) cells.shift()
  if (!cell && text.endsWith('|')) cells.pop()
  return cells
}

export function answerBlocks(content: string, citations: Citation[] = []): AnswerBlock[] {
  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  const blocks: AnswerBlock[] = []
  const heading = (line: string) => /^ {0,3}(#{2,3})[\t ]+(.+)$/.exec(line)
  const item = (line: string) => /^ {0,3}(?:([-+*])|([0-9]{1,6})[.)])[\t ]+(.+)$/.exec(line)
  const quote = (line: string) => /^ {0,3}>[\t ]?(.*)$/.exec(line)
  const inline = (text: string) => answerParts(text, citations)
  const table = (start: number) => {
    const headers = tableCells(lines[start]!), separator = tableCells(lines[start + 1] || '')
    // Require two or more nonempty headers, a matching strict separator, and
    // at least one body row. Never silently pad, truncate, or drop malformed rows.
    if (!headers || headers.length < 2 || headers.some(cell => !cell) || !separator
      || separator.length !== headers.length || !separator.every(cell => /^:?-{3,}:?$/.test(cell))) return null
    const rows: string[][] = []
    let end = start + 2
    while (end < lines.length && lines[end]!.trim() && lines[end]!.includes('|')) {
      if (heading(lines[end]!) || item(lines[end]!) || quote(lines[end]!)) break
      const cells = tableCells(lines[end]!)
      if (!cells || cells.length !== headers.length) return null
      rows.push(cells); end++
    }
    return rows.length ? { headers, rows, end } : null
  }
  let i = 0
  while (i < lines.length) {
    const line = lines[i]!
    if (!line.trim()) { i++; continue }
    const title = heading(line), listItem = item(line), quoted = quote(line)
    if (title) {
      blocks.push({ type: 'heading', level: title[1]!.length as 2 | 3, parts: inline(title[2]!) })
      i++
    } else if (listItem) {
      const ordered = Boolean(listItem[2]), items: AnswerPart[][] = []
      while (i < lines.length) {
        const next = item(lines[i]!)
        if (!next || Boolean(next[2]) !== ordered) break
        items.push(inline(next[3]!)); i++
      }
      blocks.push({ type: 'list', ordered, start: ordered ? Number(listItem[2]) : 1, items })
    } else if (quoted) {
      const text: string[] = []
      while (i < lines.length) {
        const next = quote(lines[i]!)
        if (!next) break
        text.push(next[1]!); i++
      }
      blocks.push({ type: 'quote', parts: inline(text.join('\n')) })
    } else {
      const parsedTable = table(i)
      if (parsedTable) {
        blocks.push({ type: 'table', headers: parsedTable.headers.map(inline), rows: parsedTable.rows.map(row => row.map(inline)) })
        i = parsedTable.end
        continue
      }
      const text = [line]; i++
      // Do not salvage a suffix of a malformed contiguous pipe block as a table.
      while (i < lines.length && lines[i]!.trim() && !heading(lines[i]!) && !item(lines[i]!) && !quote(lines[i]!)
        && (lines[i - 1]!.includes('|') || !table(i))) {
        text.push(lines[i]!); i++
      }
      blocks.push({ type: 'paragraph', parts: inline(text.join('\n')) })
    }
  }
  return blocks
}


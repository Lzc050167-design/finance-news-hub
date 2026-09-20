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


import { describe, expect, it } from 'vitest'
import { safeCitationHref, citationParts, validCitations } from './citations'
const source = { index: 1, title: 'Evidence', source: 'Official', origin: 'local', url: 'https://example.com/article' }
describe('Citation safety', () => {
  it.each(['javascript:alert(1)', 'data:text/html,<script>', '//evil.test', '/admin', 'https://u:p@example.com', 'https://example.com\\@evil.test', 'https://exa\nmple.com', 'not a url'])('blocks unsafe href %s', value => expect(safeCitationHref(value)).toBeNull())
  it('allows only http(s) or explicit local article paths', () => {
    expect(safeCitationHref('https://example.com/a?q=1')).toBe('https://example.com/a?q=1')
    expect(safeCitationHref('/news/12')).toBe('/news/12')
  })
  it('only makes tool-backed markers interactive, preserving unknown markers as text', () => {
    const parts = citationParts('<script>alert(1)</script> fact [1] and [99]', [source])
    expect(parts.filter(p => p.citation)).toHaveLength(1)
    expect(parts.map(p => p.text).join('')).toContain('<script>')
    expect(parts.find(p => p.text === '[99]')?.citation).toBeUndefined()
  })
  it('deduplicates citations and ignores invalid indices', () => expect(validCitations([source, source, { ...source, index: -1 }])).toHaveLength(1))
})


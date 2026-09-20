import { describe, expect, it } from 'vitest'
import { parseFilters, filterQuery, newsParams, utcDate, filterSaved } from './reading'
import { parseReadingList } from '../composables/useReadingList'
import type { NewsItem } from '@/types'

describe('Reading filters', () => {
  it('sanitizes malformed route query and keeps combined filters', () => {
    expect(parseFilters({ page: '-1', source: 'NaN', q: ['bad'], sort: 'injected', range: 'bad' })).toEqual(parseFilters({}))
    const filters = parseFilters({ q: ' AI ', source: '2', category: 'ai', range: 'today', sort: 'published_asc', page: '3' })
    expect(parseFilters(filterQuery(filters))).toEqual(filters)
    expect(newsParams(filters, new Date('2026-09-13T20:00:00Z'))).toMatchObject({ keyword: 'AI', source_id: 2, category: 'ai', page: 3, sort: 'published_asc', start_date: '2026-09-13T16:00:00.000', end_date: '2026-09-13T20:00:00.000' })
  })
  it('uses Beijing midnight across year and leap-day boundaries', () => {
    expect(newsParams(parseFilters({ range: 'today' }), new Date('2027-01-01T00:00:00+08:00')).start_date).toBe('2026-12-31T16:00:00.000')
    expect(newsParams(parseFilters({ range: 'today' }), new Date('2027-01-01T00:00:00+08:00')).end_date).toBe('2026-12-31T16:00:00.001')
    expect(newsParams(parseFilters({ range: 'today' }), new Date('2028-02-29T18:00:00+08:00')).start_date).toBe('2028-02-28T16:00:00.000')
  })
  it('parses naive UTC consistently and rejects invalid dates', () => {
    expect(utcDate('2026-09-13T20:00:00')?.toISOString()).toBe('2026-09-13T20:00:00.000Z')
    expect(utcDate('bad')).toBeNull()
    expect(utcDate('2026-09-14T04:00:00+08:00')?.toISOString()).toBe('2026-09-13T20:00:00.000Z')
  })
  it('filters saved items using the same source/category/date/keyword intersection', () => {
    const item = { id: 1, title: 'AI market', source_id: 2, category_slug: 'ai', published_at: '2026-09-13T20:00:00' } as NewsItem
    const items = [item, { ...item, id: 2, source_id: 3 }, { ...item, id: 3, published_at: null }]
    expect(filterSaved(items, parseFilters({ q: 'ai', source: '2', category: 'ai', range: 'today' }), new Date('2026-09-14T00:00:00Z')).map(x => x.id)).toEqual([1])
  })
  it('does not silently accept damaged storage or duplicate IDs', () => {
    expect(() => parseReadingList('{')).toThrow()
    expect(() => parseReadingList('{}')).toThrow()
    const item = { id: 1, title: 'One', source_id: 2, source_name: 'Source' }
    expect(parseReadingList(JSON.stringify([item, item, { ...item, id: '2' }]))).toHaveLength(1)
  })
})


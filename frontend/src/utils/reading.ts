import type { NewsItem } from '@/types'
import type { NewsListParams } from '@/api/news'

export type TimeRange = 'all' | 'today' | '7d' | '30d'
export interface ReadingFilters {
  keyword: string
  category: string
  source: string
  range: TimeRange
  sort: 'published_desc' | 'published_asc'
  page: number
}
export function parseFilters(query: Record<string, unknown>): ReadingFilters {
  const text = (key: string) => typeof query[key] === 'string' ? query[key] as string : ''
  const positive = (value: string) => /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) && Number(value) > 0
  return {
    keyword: text('q').trim().slice(0, 200), category: text('category').slice(0, 80),
    source: positive(text('source')) ? text('source') : '',
    range: ['today', '7d', '30d'].includes(text('range')) ? text('range') as TimeRange : 'all',
    sort: text('sort') === 'published_asc' ? 'published_asc' : 'published_desc',
    page: positive(text('page')) && Number(text('page')) <= 100000 ? Number(text('page')) : 1,
  }
}
export function filterQuery(filters: ReadingFilters) {
  return { q: filters.keyword || undefined, category: filters.category || undefined,
    source: filters.source || undefined, range: filters.range === 'all' ? undefined : filters.range,
    sort: filters.sort === 'published_desc' ? undefined : filters.sort,
    page: filters.page === 1 ? undefined : String(filters.page) }
}
export function newsParams(filters: ReadingFilters, now = new Date()): NewsListParams {
  let start: Date | undefined
  if (filters.range === 'today') {
    const beijing = new Date(now.getTime() + 8 * 3600000)
    start = new Date(Date.UTC(beijing.getUTCFullYear(), beijing.getUTCMonth(), beijing.getUTCDate()) - 8 * 3600000)
  } else if (filters.range !== 'all') {
    start = new Date(now.getTime() - (filters.range === '7d' ? 7 : 30) * 86400000)
  }
  // Database timestamps are UTC without timezone. Do not send local wall-clock time.
  return { page: filters.page, page_size: 10, keyword: filters.keyword || undefined,
    category: filters.category || undefined, source_id: filters.source ? Number(filters.source) : undefined,
    sort: filters.sort, start_date: start?.toISOString().replace('Z', ''),
    // At the exact Beijing midnight the API still requires start < end.
    end_date: start ? new Date(Math.max(now.getTime(), start.getTime() + 1)).toISOString().replace('Z', '') : undefined }
}
export function utcDate(value: string | null): Date | null {
  if (!value) return null
  const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value.replace(' ', 'T') + 'Z')
  return Number.isNaN(date.getTime()) ? null : date
}
export function beijingDate(value: string | null) {
  const date = utcDate(value)
  return date ? new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(date) : '时间未标注'
}
export function plainText(value: string | null) { return (value || '').replace(/<[^>]*>/g, '').trim() }
export function filterSaved(items: NewsItem[], filters: ReadingFilters, now = new Date()) {
  const params = newsParams(filters, now)
  const start = utcDate(params.start_date || null)?.getTime()
  const end = utcDate(params.end_date || null)?.getTime()
  return items.filter(item => {
    const date = utcDate(item.published_at)?.getTime()
    return (!filters.category || item.category_slug === filters.category)
      && (!filters.source || item.source_id === Number(filters.source))
      && (!filters.keyword || (item.title + ' ' + plainText(item.summary)).toLowerCase().includes(filters.keyword.toLowerCase()))
      && (start === undefined || (date !== undefined && date >= start && date <= end!))
  }).sort((a, b) => {
    // Undated items always go last; IDs make timestamp ties deterministic.
    const aTime = utcDate(a.published_at)?.getTime(), bTime = utcDate(b.published_at)?.getTime()
    if (aTime === undefined || bTime === undefined) return aTime === bTime ? b.id - a.id : aTime === undefined ? 1 : -1
    return (aTime - bTime || a.id - b.id) * (filters.sort === 'published_asc' ? 1 : -1)
  })
}


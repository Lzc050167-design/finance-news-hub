import { ref, onMounted, onUnmounted } from 'vue'
import type { NewsItem } from '@/types'

export const READING_KEY = 'fnh_read_later_v1'
export function parseReadingList(raw: string | null): NewsItem[] {
  const data: unknown = JSON.parse(raw || '[]')
  if (!Array.isArray(data)) throw new Error('Invalid reading list')
  const seen = new Set<number>()
  return data.filter((item): item is NewsItem => {
    if (!item || !Number.isSafeInteger(item.id) || item.id < 1 || typeof item.title !== 'string'
      || typeof item.source_name !== 'string' || !Number.isSafeInteger(item.source_id) || seen.has(item.id)) return false
    seen.add(item.id)
    return ['summary', 'category_slug', 'category_name', 'published_at'].every(key => item[key] == null || typeof item[key] === 'string')
  }).slice(0, 100)
}
export function useReadingList() {
  const saved = ref<NewsItem[]>([])
  const storageError = ref('')
  function reload() {
    try { saved.value = parseReadingList(localStorage.getItem(READING_KEY)); storageError.value = '' }
    catch { storageError.value = '无法读取稍后读。请检查浏览器存储设置；原记录未被覆盖。' }
  }
  function toggle(item: NewsItem) {
    try {
      // Read latest storage before writing so another tab's changes are preserved.
      const latest = parseReadingList(localStorage.getItem(READING_KEY))
      const exists = latest.some(entry => entry.id === item.id)
      if (!exists && latest.length >= 100) { storageError.value = '最多保存 100 条，请先移除已读资讯。'; return }
      const next = exists ? latest.filter(entry => entry.id !== item.id) : [{
        id: item.id, title: item.title.slice(0, 1000), summary: (item.summary || '').slice(0, 2000),
        source_name: item.source_name, source_id: item.source_id, category_slug: item.category_slug,
        category_name: item.category_name, published_at: item.published_at,
        original_url: null, image_url: null, author: null, status: item.status,
      }, ...latest]
      localStorage.setItem(READING_KEY, JSON.stringify(next))
      saved.value = next
      storageError.value = ''
    } catch { storageError.value = '保存失败：浏览器存储不可用或记录损坏，本次未覆盖原记录。' }
  }
  const storageListener = (event: StorageEvent) => { if (event.key === READING_KEY || event.key === null) reload() }
  onMounted(() => { reload(); window.addEventListener('storage', storageListener) })
  onUnmounted(() => window.removeEventListener('storage', storageListener))
  return { saved, storageError, toggle, reload }
}


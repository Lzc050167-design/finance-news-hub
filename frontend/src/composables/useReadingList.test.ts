// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import { READING_KEY, useReadingList } from './useReadingList'
import type { NewsItem } from '@/types'
const item: NewsItem = { id: 1, title: 'Saved article', summary: 'Summary', source_name: 'Official', source_id: 1,
  category_slug: 'ai', category_name: 'AI', published_at: '2026-09-14T01:00:00', status: 'published', author: null, original_url: null, image_url: null }
let list: ReturnType<typeof useReadingList>
let wrapper: ReturnType<typeof mount>
beforeEach(() => {
  localStorage.clear()
  wrapper = mount(defineComponent({ setup() { list = useReadingList(); return () => h('div') } }))
})
afterEach(() => { wrapper.unmount(); vi.restoreAllMocks() })
describe('Local reading list', () => {
  it('reports storage failure without falsely claiming an item was saved', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementationOnce(() => { throw new DOMException('Quota exceeded') })
    list.toggle(item)
    expect(list.saved.value).toEqual([])
    expect(list.storageError.value).toContain('保存失败')
    expect(localStorage.getItem(READING_KEY)).toBeNull()
  })
  it('never silently drops an existing item when the 100-item limit is reached', () => {
    const saved = Array.from({ length: 100 }, (_, index) => ({ ...item, id: index + 1 }))
    localStorage.setItem(READING_KEY, JSON.stringify(saved)); list.reload()
    list.toggle({ ...item, id: 101 })
    expect(list.saved.value).toHaveLength(100)
    expect(list.storageError.value).toContain('最多保存 100 条')
    expect(JSON.parse(localStorage.getItem(READING_KEY)!)).toEqual(saved)
  })
  it('syncs other tabs and preserves damaged storage for recovery', async () => {
    localStorage.setItem(READING_KEY, JSON.stringify([item]))
    window.dispatchEvent(new StorageEvent('storage', { key: READING_KEY })); await nextTick()
    expect(list.saved.value).toHaveLength(1)
    localStorage.setItem(READING_KEY, '{broken')
    list.toggle({ ...item, id: 2 })
    expect(localStorage.getItem(READING_KEY)).toBe('{broken')
    expect(list.storageError.value).toContain('未覆盖原记录')
  })
})


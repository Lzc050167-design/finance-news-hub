// @vitest-environment jsdom
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import NewsCard from './NewsCard.vue'

vi.mock('vue-router', () => ({
  RouterLink: { template: '<a><slot /></a>' },
}))

const baseNews = {
  id: 1, title: '测试新闻', summary: '摘要', source_name: 'TestSource', source_id: 1,
  category_slug: null, category_name: '财经资讯', author: null, original_url: null,
  image_url: null, status: 'published',
}

function naiveUtc(hoursAgo: number, extraMinutes = 0): string {
  return new Date(Date.now() - (hoursAgo * 3600 + extraMinutes * 60) * 1000)
    .toISOString().slice(0, 19).replace('T', ' ')
}

function render(publishedAt: string | null) {
  return mount(NewsCard, {
    props: { news: { ...baseNews, published_at: publishedAt }, featured: false, compact: false },
  })
}

describe('NewsCard.formatDate', () => {
  it('parses naive UTC timestamps as UTC for relative times (8h offset bug)', () => {
    // In a UTC+8 browser the old new Date(value) parse would show "10 分钟前".
    const wrapper = render(naiveUtc(8, 10))
    expect(wrapper.text()).toContain('8 小时前')
  })

  it('shows 刚刚 for timestamps under an hour old', () => {
    const wrapper = render(naiveUtc(0, 30))
    expect(wrapper.text()).toContain('刚刚')
  })

  it('shows days for timestamps under a week old', () => {
    const wrapper = render(naiveUtc(48))
    expect(wrapper.text()).toContain('2 天前')
  })

  it('falls back to Beijing date for timestamps a week or older', () => {
    const date = new Date(Date.now() - 8 * 86400000)
    const expected = new Intl.DateTimeFormat('zh-CN', {
      timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(date)
    expect(expected).toMatch(/^\d{4}\/\d{2}\/\d{2}$/)
    const wrapper = render(naiveUtc(24 * 8))
    expect(wrapper.text()).toContain(expected)
  })

  it('handles missing or invalid dates', () => {
    expect(render(null).text()).toContain('发布时间未提供')
    expect(render('not-a-date').text()).toContain('发布时间未提供')
  })
})

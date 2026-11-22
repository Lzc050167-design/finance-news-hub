// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import NewsDetailView from './NewsDetailView.vue'
import { getNewsDetail } from '@/api/news'

vi.mock('vue-router', () => ({ useRoute: () => ({ params: { id: '32' } }) }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: false }) }))
vi.mock('@/api/news', () => ({ getNewsDetail: vi.fn(), recordNewsView: vi.fn(), translateNews: vi.fn() }))
vi.mock('@/api/comments', () => ({ getComments: vi.fn().mockResolvedValue({ data: [] }), createComment: vi.fn(), deleteComment: vi.fn() }))
vi.mock('@/api/users', () => ({ followUser: vi.fn(), getUserProfile: vi.fn(), unfollowUser: vi.fn() }))
vi.mock('@/api/messages', () => ({ sendMessage: vi.fn() }))

const article = {
  id: 32, title: '耐克瞄准板球运动', summary: null, content: null,
  source_name: 'Seeking Alpha', category_name: '其他', published_at: null,
  original_url: 'https://example.com/original',
}

function render(data: Record<string, unknown> = {}) {
  vi.mocked(getNewsDetail).mockResolvedValue({ data: { ...article, ...data } } as any)
  return mount(NewsDetailView, {
    global: {
      directives: { loading: () => {} },
      stubs: {
        ElCard: { template: '<section><slot /></section>' },
        ElPopover: { template: '<div><slot name="reference" /></div>' },
        ElButton: { template: '<button><slot /></button>' },
        ElAlert: { props: ['title'], template: '<div role="alert">{{ title }}<slot /></div>' },
        ElTag: { template: '<span><slot /></span>' },
        ElDivider: true, ElIcon: true, ElEmpty: true, ElInput: true,
        RouterLink: true, CommentItem: true,
      },
    },
  })
}

describe('news body availability', () => {
  beforeEach(() => vi.clearAllMocks())

  it('explains unavailable body and keeps the original link', async () => {
    const wrapper = render()
    await flushPromises()
    expect(wrapper.text()).toContain('正文暂不可用，请查看原文')
    expect(wrapper.find('.source-link a').attributes('href')).toBe(article.original_url)
    expect(wrapper.text()).not.toContain('$$/$/$')
    wrapper.unmount()
  })

  it('labels a source summary rather than presenting it as full text', async () => {
    const wrapper = render({ summary: '财联社报道相关公司提交了招股说明书。' })
    await flushPromises()
    expect(wrapper.text()).toContain('未获取到完整正文，以下仅为来源摘要')
    expect(wrapper.find('.detail-summary-fallback').text()).toContain('财联社报道')
    wrapper.unmount()
  })

  it('renders available article content without a missing-body notice', async () => {
    const wrapper = render({ content: '<p>完整新闻正文包含来源发布的实际报道内容。</p><script>alert(1)</script>' })
    await flushPromises()
    expect(wrapper.find('.detail-content').text()).toContain('完整新闻正文')
    expect(wrapper.text()).not.toContain('正文暂不可用')
    expect(wrapper.find('.detail-content script').exists()).toBe(false)
    wrapper.unmount()
  })

  it('does not render a nonfunctional original button when no URL exists', async () => {
    const wrapper = render({ original_url: null })
    await flushPromises()
    expect(wrapper.find('.detail-actions button').exists()).toBe(false)
    wrapper.unmount()
  })
})

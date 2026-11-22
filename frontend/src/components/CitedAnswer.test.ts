// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import CitedAnswer from './CitedAnswer.vue'
import type { Citation } from '@/types'

const source: Citation = { index: 1, title: '官方报道', source: '新华社', origin: 'local', url: 'https://example.com/news', published_at: '2026-11-20T00:00:00Z' }
afterEach(() => { vi.unstubAllGlobals(); document.body.replaceChildren() })

describe('CitedAnswer', () => {
  it('renders semantic layers and bold citations in the original background/conclusion order', () => {
    const wrapper = mount(CitedAnswer, { props: { messageId: 1, citations: [source], content: '## 背景\n- **事实 [1]**\n### 分析\n1. 影响\n> 原文\n## 结论\n最后给结论。\n\n再说明。' } })
    expect(wrapper.findAll('.answer-text > *').map(node => node.text())).toEqual(['背景', '事实 [1]', '分析', '影响', '原文', '结论', '最后给结论。', '再说明。'])
    expect(wrapper.findAll('.answer-text h2')).toHaveLength(2)
    expect(wrapper.find('.answer-text h3').text()).toBe('分析')
    expect(wrapper.findAll('.answer-text p')).toHaveLength(2)
    expect(wrapper.find('ul li strong .inline-citation').text()).toBe('[1]')
    expect(wrapper.find('ol li').text()).toBe('影响')
    expect(wrapper.find('blockquote').text()).toBe('原文')
    wrapper.unmount()
  })
  it('renders a semantic comparison table inside a keyboard-accessible scroll wrapper', () => {
    const wrapper = mount(CitedAnswer, { props: { messageId: 4, citations: [source], content: '背景。\n| 方案 | 费用 |\n| :--- | ---: |\n| **A [1]** | 10 [99] |\n| B | |\n结论。' } })
    expect(wrapper.findAll('.answer-text > *').map(node => node.element.tagName)).toEqual(['P', 'DIV', 'P'])
    expect(wrapper.get('.answer-table-wrapper').attributes('tabindex')).toBe('0')
    expect(wrapper.get('.answer-table-wrapper').attributes('role')).toBe('region')
    expect(wrapper.findAll('.answer-table-wrapper thead th[scope="col"]').map(node => node.text())).toEqual(['方案', '费用'])
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.findAll('tbody td').map(node => node.text())).toEqual(['A [1]', '10 [99]', 'B', ''])
    expect(wrapper.get('tbody strong .inline-citation').text()).toBe('[1]')
    expect(wrapper.findAll('.inline-citation')).toHaveLength(1)
    wrapper.unmount()
  })
  it.each([
    '| A | B |\n| -- | --- |\n| 1 | 2 |',
    '| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 |',
  ])('renders malformed tables as unchanged text: %s', content => {
    const wrapper = mount(CitedAnswer, { props: { messageId: 5, content } })
    expect(wrapper.find('table').exists()).toBe(false)
    expect(wrapper.get('.answer-text p').element.textContent).toBe(content)
    wrapper.unmount()
  })
  it('escapes HTML in table headers and cells and leaves arbitrary Markdown links as text', () => {
    const header = '<img src=x onerror=alert(1)>', cell = '<script>alert(1)</script><a href="javascript:alert(1)">恶意</a>'
    const link = '[链接](https://evil.example) ![图](x)'
    const wrapper = mount(CitedAnswer, { props: { messageId: 6, citations: [source], content: `| ${header} | 名称 |\n| --- | --- |\n| **${cell}** | ${link} [1] |` } })
    expect(wrapper.get('thead th').text()).toBe(header)
    expect(wrapper.get('tbody td strong').text()).toBe(cell)
    expect(wrapper.get('tbody').text()).toContain(link)
    expect(wrapper.find('.answer-text script, .answer-text img, .answer-text a').exists()).toBe(false)
    expect(wrapper.get('table').html()).toContain('&lt;img')
    expect(wrapper.get('table').html()).toContain('&lt;script&gt;')
    expect(wrapper.findAll('table .inline-citation')).toHaveLength(1)
    wrapper.unmount()
  })
  it('escapes HTML and never creates arbitrary links or images from Markdown', () => {
    const wrapper = mount(CitedAnswer, { props: { messageId: 2, citations: [source], content: '<script>alert(1)</script><img src=x onerror=alert(1)>\n[链接](https://evil.example) ![图](x) **粗体** [99] [1]' } })
    expect(wrapper.find('.answer-text script, .answer-text img, .answer-text a').exists()).toBe(false)
    expect(wrapper.find('.answer-text').text()).toContain('<script>')
    expect(wrapper.find('.answer-text').text()).toContain('[99]')
    expect(wrapper.findAll('.inline-citation')).toHaveLength(1)
    expect(wrapper.find('.answer-text strong').text()).toBe('粗体')
    wrapper.unmount()
  })
  it.each([
    '证据 [1]',
    '| 项目 [1] | 值 |\n| --- | --- |\n| A | 10 |',
    '| 项目 | 值 |\n| --- | --- |\n| A | **10 [1]** |',
  ])('opens the sources and focuses the matching card on citation click: %s', async content => {
    const scroll = vi.fn()
    vi.stubGlobal('HTMLElement', window.HTMLElement)
    const previous = HTMLElement.prototype.scrollIntoView
    HTMLElement.prototype.scrollIntoView = scroll
    const wrapper = mount(CitedAnswer, { attachTo: document.body, props: { messageId: 'session-5', citations: [source], content } })
    await wrapper.get('.evidence-toggle').trigger('click')
    expect(wrapper.get('.evidence-toggle').attributes('aria-expanded')).toBe('false')
    await wrapper.get('.inline-citation').trigger('click')
    expect(wrapper.get('.evidence-toggle').attributes('aria-expanded')).toBe('true')
    expect(document.activeElement?.id).toBe('evidence-session-5-1')
    expect(wrapper.get('.evidence-card').classes()).toContain('selected')
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest', behavior: 'auto' })
    wrapper.unmount()
    HTMLElement.prototype.scrollIntoView = previous
  })
  it('shows source media, date, and an explicit unknown date without unsafe URLs', () => {
    const wrapper = mount(CitedAnswer, { props: { messageId: 3, content: '正文', citations: [source, { ...source, index: 2, source: '', url: 'javascript:alert(1)', published_at: null }, { ...source, index: 3, published_at: 'invalid' }] } })
    const cards = wrapper.findAll('.evidence-card')
    expect(cards[0]!.text()).toContain('新华社')
    expect(cards[0]!.get('time').attributes('datetime')).toBe('2026-11-20T00:00:00.000Z')
    expect(cards[0]!.get('time').text()).toBe('2026/11/20')
    expect(cards[0]!.get('a').attributes('rel')).toBe('noopener noreferrer')
    expect(cards[1]!.text()).toContain('来源未标注')
    expect(cards[1]!.get('time').text()).toBe('发布日期未知')
    expect(cards[2]!.get('time').text()).toBe('发布日期未知')
    expect(cards[1]!.find('a').exists()).toBe(false)
    expect(cards[1]!.text()).toContain('未提供可用链接')
    wrapper.unmount()
  })
})

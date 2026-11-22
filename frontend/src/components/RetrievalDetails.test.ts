// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { reactive, ref } from 'vue'
import RetrievalDetails from './RetrievalDetails.vue'
import AgentChatView from '@/views/AgentChatView.vue'
import { useAgentDesk } from '@/composables/useAgentDesk'
import type { AgentMessage, RetrievalAction, ToolCallInfo } from '@/types'

vi.mock('@/composables/useAgentDesk', () => ({ useAgentDesk: vi.fn() }))
vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ replace: vi.fn() }) }))
vi.mock('element-plus', () => ({ ElMessageBox: { confirm: vi.fn() } }))

const call: ToolCallInfo = {
  name: 'web_search', arguments: { query: '宏观经济', limit: 5 }, result_summary: 'PRIVATE_TOOL_LOG',
  status: 'ok', searched: true, count: 2, scope: { query: '宏观经济', days: 7 }, message: '已检索最近七天。', action: null,
}
const statuses: [string, string, RetrievalAction | null][] = [
  ['ok', '检索完成', null], ['no_results', '未找到结果', 'refine_query'],
  ['related_only', '仅有相关资料', 'refine_query'], ['not_configured', '联网检索未配置', 'contact_admin'],
  ['disabled', '本轮未启用联网', 'edit_query'], ['invalid_arguments', '检索参数无效', 'edit_query'],
  ['invalid_category', '新闻分类无效', 'edit_query'], ['tool_failed', '检索工具失败', 'retry'],
]

function render(overrides: Partial<ToolCallInfo> = {}) {
  return mount(RetrievalDetails, { props: { calls: [{ ...call, ...overrides }] } })
}

describe('RetrievalDetails', () => {
  it('keeps parameters folded into native retrieval details, never showing result_summary', () => {
    const wrapper = render()
    expect(wrapper.get('details').attributes('open')).toBeUndefined()
    expect(wrapper.get('summary').text()).toContain('检索详情')
    expect(wrapper.get('summary').text()).not.toContain('宏观经济')
    expect(wrapper.text()).toContain('结果数量：2')
    expect(wrapper.text()).toContain('已执行检索')
    expect(wrapper.text()).toContain('检索范围')
    expect(wrapper.text()).toContain('"days": 7')
    expect(wrapper.text()).toContain('"limit": 5')
    expect(wrapper.text()).toContain('已检索最近七天。')
    expect(wrapper.text()).not.toContain('PRIVATE_TOOL_LOG')
    wrapper.unmount()
  })
  it.each(statuses)('labels %s and provides the corresponding action', async (status, label, action) => {
    const wrapper = render({ status, action, count: 0, searched: status === 'no_results' || status === 'related_only', message: '' })
    expect(wrapper.get('summary').text()).toContain(label)
    expect(wrapper.text()).toContain('结果数量：0')
    if (action && action !== 'contact_admin') {
      expect(wrapper.get('button').text()).toContain('填入草稿')
      await wrapper.get('button').trigger('click')
      expect(wrapper.emitted('draft')).toEqual([[action, '宏观经济']])
    } else if (action === 'contact_admin') {
      expect(wrapper.text()).toContain('未执行检索')
      await wrapper.get('button').trigger('click')
      expect(wrapper.get('[role="status"]').text()).toContain('WEB_SEARCH_API_KEY')
      expect(wrapper.get('[role="status"]').text()).toContain('WEB_SEARCH_PROVIDER')
      expect(wrapper.emitted('draft')).toBeUndefined()
      expect(wrapper.find('a').exists()).toBe(false)
    } else expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })
  it('offers status-specific recovery if an optional action was omitted', async () => {
    const wrapper = render({ status: 'no_results', action: undefined })
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('draft')?.[0]?.[0]).toBe('refine_query')
    wrapper.unmount()
  })
  it.each(['{"status":"no_results","count":0}', '{"status":"not_configured","message":"Traceback (most recent call last):'])('does not parse a historical result summary: %s', summary => {
    const wrapper = mount(RetrievalDetails, { props: { calls: [{ name: 'legacy_search', arguments: { keyword: '旧提问' }, result_summary: summary }] } })
    expect(wrapper.get('h4').text()).toBe('legacy_search')
    expect(wrapper.text()).toContain('旧提问')
    expect(wrapper.text()).toContain('历史记录未提供结构化检索状态')
    expect(wrapper.text()).not.toContain('结果数量')
    expect(wrapper.text()).not.toContain('未找到结果')
    expect(wrapper.text()).not.toContain('Traceback')
    expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })
  it('uses new-field defaults only for structured calls, and tolerates unknown statuses', async () => {
    const wrapper = render({ status: 'ok', count: undefined, searched: undefined, scope: undefined, message: undefined })
    expect(wrapper.text()).toContain('结果数量：0')
    expect(wrapper.text()).toContain('未执行检索')
    expect(wrapper.text()).toContain('未提供范围')
    await wrapper.setProps({ calls: [{ ...call, status: '__proto__' }] })
    expect(wrapper.get('summary').text()).toContain('状态未知')
    expect(wrapper.find('button').exists()).toBe(false)
    wrapper.unmount()
  })
  it.each([
    'Traceback (most recent call last):\n  File "/app/secret.py", line 3\nValueError: SECRET',
    'TypeError: SECRET\n    at search (/app/search.js:2:4)',
    'java.lang.RuntimeException: SECRET\n  at com.example.Search.run(Search.java:3)',
    'search@https://example.com/private.js:3:4',
  ])('hides raw diagnostic messages and nested stacks: %s', message => {
    const wrapper = render({ status: 'tool_failed', message, arguments: { query: '经济', stack: 'PRIVATE_STACK' }, scope: { nested: { traceback: message } } })
    expect(wrapper.text()).toContain('诊断信息已隐藏')
    expect(wrapper.text()).toContain('检索工具失败')
    expect(wrapper.text()).not.toContain('SECRET')
    expect(wrapper.text()).not.toContain('PRIVATE_STACK')
    expect(wrapper.text()).not.toContain('private.js')
    wrapper.unmount()
  })
  it('escapes messages and parameters instead of rendering HTML or links', () => {
    const wrapper = render({ message: '<img src=x onerror=alert(1)>', arguments: { query: '<a href="javascript:alert(1)">test</a>' } })
    expect(wrapper.find('img, a, script').exists()).toBe(false)
    expect(wrapper.text()).toContain('<img')
    wrapper.unmount()
  })
  it('disables draft actions while the parent cannot accept input', async () => {
    const wrapper = render({ status: 'tool_failed', action: 'retry' })
    await wrapper.setProps({ disabled: true })
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('draft')).toBeUndefined()
    wrapper.unmount()
  })
})

describe('retrieval draft integration', () => {
  beforeEach(() => vi.clearAllMocks())
  afterEach(() => document.body.replaceChildren())
  function desk(tool: Partial<ToolCallInfo> = {}) {
    const messages: AgentMessage[] = [
      { id: 10, role: 'user', content: '请分析近期宏观经济新闻', created_at: '' },
      { id: 11, role: 'assistant', content: '## 结论\n暂缺证据。', tool_calls: [{ ...call, ...tool }], created_at: '' },
      { id: 12, role: 'user', content: '后来的问题，不应被拿来重试', created_at: '' },
    ]
    const state = reactive({ messages, draft: '', pending: false, loading: false, loaded: true, uncertain: false, error: '', revision: 0 })
    const result: ReturnType<typeof useAgentDesk> = {
      sessions: ref([{ id: 1, user_id: 1, title: '研究', created_at: '', last_interaction_at: null }]),
      currentId: ref(1), current: ref(state) as ReturnType<typeof useAgentDesk>['current'], states: reactive({ 1: state }),
      creating: ref(false), listing: ref(false), listError: ref(''), deleting: reactive(new Set<number>()),
      loadSessions: vi.fn().mockResolvedValue(undefined), loadHistory: vi.fn().mockResolvedValue(undefined),
      select: vi.fn().mockResolvedValue(undefined), create: vi.fn().mockResolvedValue(undefined), send: vi.fn().mockResolvedValue(undefined), remove: vi.fn().mockResolvedValue(true),
    }
    vi.mocked(useAgentDesk).mockReturnValue(result)
    const wrapper = mount(AgentChatView, { attachTo: document.body, global: { stubs: { RouterLink: true } } })
    return { wrapper, state, result }
  }
  it.each(['retry', 'refine_query', 'edit_query'] as const)('only fills the original question draft for %s without sending', async action => {
    const { wrapper, state, result } = desk({ action, status: 'tool_failed' })
    await flushPromises()
    await wrapper.get('.retrieval-actions button').trigger('click')
    expect(state.draft).toContain('请分析近期宏观经济新闻')
    expect(state.draft).not.toContain('后来的问题')
    if (action === 'refine_query') expect(state.draft).toContain('调整关键词或扩大时间范围')
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toBe(state.draft)
    expect(document.activeElement?.id).toBe('research-question')
    expect(result.send).not.toHaveBeenCalled()
    expect(result.create).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain('检索步骤')
    expect(wrapper.text()).not.toContain('PRIVATE_TOOL_LOG')
    wrapper.unmount()
  })
  it('shows a configuration hint without modifying the draft or sending', async () => {
    const { wrapper, state, result } = desk({ status: 'not_configured', action: 'contact_admin' })
    state.draft = '保留原草稿'
    await wrapper.get('.retrieval-actions button').trigger('click')
    expect(wrapper.get('.retrieval-hint[role="status"]').text()).toContain('直连千问 qwen-plus 可复用 LLM_API_KEY')
    expect(state.draft).toBe('保留原草稿')
    expect(result.send).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it.each(['pending', 'loading', 'uncertain', 'unloaded'] as const)('preserves the draft when the conversation is %s', async flag => {
    const { wrapper, state, result } = desk({ status: 'tool_failed', action: 'retry' })
    state.draft = '保留草稿'
    if (flag === 'unloaded') state.loaded = false
    else state[flag] = true
    await flushPromises()
    expect(wrapper.get('.retrieval-actions button').attributes('disabled')).toBeDefined()
    wrapper.getComponent(RetrievalDetails).vm.$emit('draft', 'retry', '关键词')
    await flushPromises()
    expect(state.draft).toBe('保留草稿')
    expect(result.send).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it('respects the 4000-character composer limit', async () => {
    const { wrapper, state, result } = desk({ status: 'no_results', action: 'refine_query' })
    state.messages[0]!.content = '长问题'.repeat(1500)
    await wrapper.get('.retrieval-actions button').trigger('click')
    expect(state.draft).toHaveLength(4000)
    expect(result.send).not.toHaveBeenCalled()
    wrapper.unmount()
  })
  it('keeps news overview and macro analysis prompts as draft-only entry points', async () => {
    const { wrapper, state, result } = desk()
    state.messages = []
    await flushPromises()
    const prompts = wrapper.findAll('.research-prompts button')
    expect(prompts[0]!.text()).toContain('AI 行业')
    expect(prompts[1]!.text()).toContain('宏观经济')
    await prompts[0]!.trigger('click')
    expect(state.draft).toContain('请附来源')
    expect(result.send).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})

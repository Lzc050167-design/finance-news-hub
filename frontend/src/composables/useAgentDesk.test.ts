// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import { useAgentDesk } from './useAgentDesk'
import * as api from '@/api/agent'
vi.mock('@/api/agent', () => ({ getSessions: vi.fn(), createSession: vi.fn(), getMessages: vi.fn(), chat: vi.fn(), deleteSession: vi.fn() }))
const deferred = () => { let resolve!: (value: any) => void; let reject!: (value: any) => void; const promise = new Promise<any>((yes, no) => { resolve = yes; reject = no }); return { promise, resolve, reject } }
let desk: ReturnType<typeof useAgentDesk>
let wrapper: ReturnType<typeof mount>
beforeEach(() => {
  vi.resetAllMocks()
  wrapper = mount(defineComponent({ setup() { desk = useAgentDesk(); return () => h('div') } }))
  vi.mocked(api.getMessages).mockResolvedValue({ data: [] } as any)
})
afterEach(() => wrapper.unmount())
describe('Conversation isolation', () => {
  it('does not drop a newly created conversation when an older list response arrives', async () => {
    const response = deferred()
    vi.mocked(api.getSessions).mockReturnValueOnce(response.promise).mockResolvedValueOnce({ data: [{ id: 3, title: 'New' }] } as any)
    vi.mocked(api.createSession).mockResolvedValue({ data: { id: 3, title: 'New' } } as any)
    const listing = desk.loadSessions()
    await desk.create()
    response.resolve({ data: [] }); await listing
    expect(desk.sessions.value.map(session => session.id)).toEqual([3])
    expect(desk.currentId.value).toBe(3)
  })
  it('keeps delayed history in its original session', async () => {
    const a = deferred(), b = deferred()
    vi.mocked(api.getMessages).mockImplementation(id => id === 1 ? a.promise : b.promise)
    const first = desk.select(1), second = desk.select(2)
    b.resolve({ data: [{ id: 20, content: 'B history' }] }); await second
    a.resolve({ data: [{ id: 10, content: 'A history' }] }); await first
    expect(desk.currentId.value).toBe(2)
    expect(desk.current.value?.messages[0].content).toBe('B history')
  })
  it('captures session before sending and never duplicates a pending request', async () => {
    await desk.select(1)
    desk.current.value!.draft = 'Question A'
    const answer = deferred(); vi.mocked(api.chat).mockReturnValue(answer.promise)
    const sending = desk.send(); await desk.send()
    expect(api.chat).toHaveBeenCalledTimes(1)
    await desk.select(2)
    answer.resolve({ data: { message_id: 101, content: 'Answer A', citations: [] } }); await sending
    expect(desk.current.value?.messages).toEqual([])
    await desk.select(1)
    expect(desk.current.value?.messages.slice(-1)[0]?.content).toBe('Answer A')
    expect(api.chat).toHaveBeenCalledWith(1, { message: 'Question A' })
  })
  it('isolates drafts and blocks deletion of pending conversations', async () => {
    await desk.select(1); desk.current.value!.draft = 'A'
    await desk.select(2); desk.current.value!.draft = 'B'
    await desk.select(1); expect(desk.current.value!.draft).toBe('A')
    const result = deferred(); vi.mocked(api.chat).mockReturnValue(result.promise)
    const pending = desk.send()
    expect(await desk.remove(1)).toBe(false)
    expect(api.deleteSession).not.toHaveBeenCalled()
    result.resolve({ data: { message_id: 2, content: 'Done' } }); await pending
  })
  it('requires a history check after an ambiguous failure, without auto-retrying', async () => {
    await desk.select(1); desk.current.value!.draft = 'Question'
    vi.mocked(api.chat).mockRejectedValue(new Error('timeout'))
    await desk.send()
    expect(desk.current.value!.uncertain).toBe(true)
    desk.current.value!.draft = 'Repeat'; await desk.send()
    expect(api.chat).toHaveBeenCalledTimes(1)
    await desk.loadHistory(1)
    expect(desk.current.value!.uncertain).toBe(false)
  })
  it('does not steal focus if a new conversation finishes after a manual selection', async () => {
    const response = deferred(); vi.mocked(api.createSession).mockReturnValue(response.promise)
    const pending = desk.create(); await desk.select(2)
    response.resolve({ data: { id: 3, title: 'New' } }); await pending
    expect(desk.currentId.value).toBe(2)
  })
})


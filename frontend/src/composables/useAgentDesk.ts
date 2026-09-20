import { computed, reactive, ref, onUnmounted } from 'vue'
import { getSessions, createSession, getMessages, chat, deleteSession } from '@/api/agent'
import type { AgentMessage, AgentSession } from '@/types'

interface Conversation { messages: AgentMessage[]; draft: string; loading: boolean; pending: boolean; loaded: boolean; error: string; uncertain: boolean; revision: number }
export function useAgentDesk() {
  const sessions = ref<AgentSession[]>([]), currentId = ref<number | null>(null)
  const creating = ref(false), listing = ref(false), listError = ref('')
  const states = reactive<Record<number, Conversation>>({})
  const deleting = reactive(new Set<number>())
  let disposed = false, intent = 0, temporaryId = -1, listRevision = 0
  function stateFor(id: number) {
    if (!states[id]) states[id] = { messages: [], draft: '', loading: false, pending: false, loaded: false, error: '', uncertain: false, revision: 0 }
    return states[id] // Always return Vue's proxy, including the first access.
  }
  const current = computed(() => currentId.value === null ? null : stateFor(currentId.value))
  async function loadSessions() {
    if (listing.value) return
    listing.value = true; listError.value = ''
    const revision = listRevision
    try { const result = await getSessions(); if (!disposed && revision === listRevision) sessions.value = result.data }
    catch { if (!disposed) listError.value = '对话列表加载失败，请重试。' }
    finally { if (!disposed) listing.value = false }
    // A create/delete may have committed while the list request was in flight.
    // Re-query instead of overwriting local mutations with a stale response.
    if (!disposed && revision !== listRevision) await loadSessions()
  }
  async function loadHistory(id: number) {
    const state = stateFor(id)
    if (state.pending || deleting.has(id)) return
    const revision = ++state.revision
    state.loading = true; state.error = ''
    try {
      const response = await getMessages(id)
      if (disposed || revision !== state.revision) return
      state.messages = [...response.data]; state.loaded = true; state.uncertain = false
    } catch { if (!disposed && revision === state.revision) state.error = '对话记录加载失败。请刷新记录后再发送。' }
    finally { if (!disposed && revision === state.revision) state.loading = false }
  }
  async function select(id: number) {
    intent++; currentId.value = id
    const state = stateFor(id)
    if (!state.loaded && !state.pending) await loadHistory(id)
  }
  async function create(draft = '') {
    if (creating.value) return
    creating.value = true
    const operation = ++intent
    try {
      const response = await createSession(draft ? draft.slice(0, 40) : undefined)
      if (disposed) return
      listRevision++
      sessions.value.unshift(response.data)
      const state = stateFor(response.data.id)
      state.loaded = true; state.draft = draft.slice(0, 4000)
      if (operation === intent) currentId.value = response.data.id
    } catch { if (!disposed) listError.value = '创建对话失败，请重试。' }
    finally { if (!disposed) creating.value = false }
  }
  async function send() {
    const id = currentId.value
    if (id === null) return
    const state = stateFor(id), text = state.draft.trim()
    if (!text || text.length > 4000 || state.pending || state.loading || !state.loaded || state.uncertain || deleting.has(id)) return
    // Capture ID and mark pending synchronously, before any await or navigation.
    state.pending = true; state.error = ''; state.draft = ''; state.revision++
    state.messages.push({ id: temporaryId--, session_id: id, role: 'user', content: text, created_at: new Date().toISOString() })
    try {
      const response = await chat(id, { message: text })
      if (disposed) return
      const data = response.data
      state.messages.push({ id: data.message_id, session_id: id, role: 'assistant', content: data.content,
        citations: data.citations, tool_calls: data.tool_calls, token_usage: data.token_usage, created_at: new Date().toISOString() })
    } catch {
      if (!disposed) { state.uncertain = true; state.error = '尚未确认发送结果，服务器可能仍在处理。请稍候刷新记录核对，不要立即重复发送。' }
    } finally { if (!disposed) state.pending = false }
  }
  async function remove(id: number) {
    if (stateFor(id).pending || deleting.has(id)) return false
    deleting.add(id)
    try {
      await deleteSession(id)
      if (disposed) return false
      listRevision++
      stateFor(id).revision++
      sessions.value = sessions.value.filter(session => session.id !== id)
      delete states[id]
      if (currentId.value === id) { currentId.value = null; intent++ }
      return true
    } catch { if (!disposed) listError.value = '删除失败，原对话已保留。'; return false }
    finally { deleting.delete(id) }
  }
  onUnmounted(() => { disposed = true })
  return { sessions, currentId, current, states, creating, listing, listError, deleting, loadSessions, loadHistory, select, create, send, remove }
}


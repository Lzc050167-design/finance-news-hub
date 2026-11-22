<template>
  <div class="research-room">
    <aside class="research-sidebar" aria-label="AI 对话列表">
      <div class="research-brand"><span>✳</span><div>FNH INTELLIGENCE<small>让每个问题，都有来处</small></div></div>
      <button class="research-new" :disabled="creating" @click="newConversation">{{ creating ? '正在创建…' : '＋ 新建对话' }}</button>
      <div class="research-session-list">
        <p v-if="listing" class="desk-note" role="status">正在加载对话…</p>
        <div v-for="session in sessions" :key="session.id" class="research-session" :class="{ active: currentId === session.id }">
          <button class="session-select" :aria-pressed="currentId === session.id" @click="select(session.id)"><span>{{ session.title || '新对话' }}</span><small>{{ states[session.id]?.pending ? '正在生成…' : '继续探索 →' }}</small></button>
          <button class="session-delete" :aria-label="'删除对话：' + (session.title || '新对话')" :disabled="states[session.id]?.pending || deleting.has(session.id)" @click="deleteConversation(session.id)">×</button>
        </div>
      </div>
      <div v-if="listError" class="desk-error" role="alert">{{ listError }}<button @click="loadSessions">重试列表</button></div>
      <p class="desk-note">对话按账号保存。AI 可能出错，请点击引用核实来源。</p>
      <router-link to="/#news" class="back-to-reading">← 返回阅读工作台</router-link>
    </aside>
    <section class="research-main">
      <header class="research-header"><div><p class="eyebrow">YOUR RESEARCH PARTNER</p><h1>{{ currentId ? sessions.find(s => s.id === currentId)?.title || '新的探索' : '从一个好问题开始' }}</h1></div><span class="research-badge">✳ AI 助手</span></header>
      <template v-if="current && currentId">
        <div ref="messageListRef" class="research-messages" aria-label="对话记录" :aria-busy="current.loading">
          <p v-if="current.loading" class="desk-note" role="status">正在加载记录…</p>
          <section v-if="!current.messages.length && !current.loading" class="research-empty">
            <span class="research-symbol">✳</span><h2>把信息，变成有根据的理解</h2><p>提出问题，检索相关新闻，再沿着引用回到原始来源。</p>
            <div class="research-prompts"><button v-for="question in questions" :key="question" @click="current.draft = question">{{ question }} <span>↗</span></button></div>
          </section>
          <article v-for="message in current.messages" :key="message.id" class="research-message" :class="message.role">
            <div class="research-author">{{ message.role === 'user' ? '你' : '✳ FNH' }}<time>{{ beijingDate(message.created_at) }}</time></div>
            <CitedAnswer v-if="message.role === 'assistant'" :content="message.content" :citations="message.citations" :message-id="currentId + '-' + message.id" />
            <p v-else class="user-message-text">{{ message.content }}</p>
            <RetrievalDetails v-if="message.role === 'assistant' && message.tool_calls?.length" :calls="message.tool_calls" :disabled="current.pending || current.loading || !current.loaded || current.uncertain" @draft="(action, query) => fillRetrievalDraft(action, query, message.id)" />
          </article>
          <p v-if="current.pending" class="research-progress" role="status">✳ 正在检索与整理证据… 你可以切换对话，回复会保留在这里。</p>
          <div v-if="current.error" class="desk-error" role="alert">{{ current.error }}<button :disabled="current.pending || current.loading" @click="loadHistory(currentId)">刷新记录</button></div>
        </div>
        <form class="research-composer" @submit.prevent="send">
          <label class="sr-only" for="research-question">向 FNH 提问</label>
          <textarea id="research-question" v-model="current.draft" rows="2" maxlength="4000" placeholder="追问背景、梳理影响，或要求提供来源…" :disabled="current.pending || current.loading || !current.loaded || current.uncertain" @keydown="handleKeydown"></textarea>
          <div class="composer-controls"><span>{{ current.draft.length }}/4000 · Enter 发送，Shift+Enter 换行</span><button :disabled="!current.draft.trim() || current.pending || current.loading || !current.loaded || current.uncertain" type="submit">{{ current.pending ? '整理中…' : '发送 ↑' }}</button></div>
          <p>AI 分析仅供参考，不构成投资建议。外部网页可能需要订阅。</p>
        </form>
      </template>
      <section v-else class="research-welcome">
        <span class="research-symbol">✳</span><p class="eyebrow">GO BEYOND THE HEADLINE</p><h2>新闻之外<br><span>再多想一步</span></h2>
        <p>梳理事实，理解背景，核对来源。<br>把下一次洞察，建立在可追溯的信息之上。</p>
        <button class="fnh-button primary" :disabled="creating" @click="newConversation">开始新对话 ↗</button>
        <div class="research-prompts"><button v-for="question in questions" :key="question" :disabled="creating" @click="create(question)">{{ question }} <span>↗</span></button></div>
      </section>
    </section>
  </div>
</template>
<script setup lang="ts">
import { ref, onMounted, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useAgentDesk } from '@/composables/useAgentDesk'
import CitedAnswer from '@/components/CitedAnswer.vue'
import RetrievalDetails from '@/components/RetrievalDetails.vue'
import type { RetrievalAction } from '@/types'
import { beijingDate } from '@/utils/reading'
const { sessions, currentId, current, states, creating, listing, listError, deleting, loadSessions, loadHistory, select, create, send, remove } = useAgentDesk()
const route = useRoute(), router = useRouter()
const messageListRef = ref<HTMLElement>()
const questions = ['最近 AI 行业有哪些值得关注的新闻？请附来源。', '梳理近期宏观经济新闻，区分事实和分析。', '有哪些官方信息源值得持续关注？']
async function fillRetrievalDraft(action: Exclude<RetrievalAction, 'contact_admin'>, query: string, messageId: number) {
  const state = current.value
  if (!state || state.pending || state.loading || !state.loaded || state.uncertain) return
  const index = state.messages.findIndex(message => message.id === messageId)
  const question = state.messages.slice(0, Math.max(index, 0)).reverse().find(message => message.role === 'user')?.content || query
  const prefix = action === 'refine_query' ? '请调整关键词或扩大时间范围，重新检索：' : ''
  state.draft = (prefix + (question || '请重新检索并附上来源。')).slice(0, 4000)
  await nextTick()
  document.getElementById('research-question')?.focus()
}
function newConversation() { create() }
function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); send() }
}
async function deleteConversation(id: number) {
  try { await ElMessageBox.confirm('删除后无法恢复，确定删除这段对话吗？', '删除对话', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }); await remove(id) }
  catch { /* Cancel/close preserves the conversation. */ }
}
watch(() => [currentId.value, current.value?.messages.length, current.value?.pending], async () => {
  await nextTick()
  if (messageListRef.value) messageListRef.value.scrollTop = messageListRef.value.scrollHeight
})
onMounted(async () => {
  await loadSessions()
  const question = typeof route.query.question === 'string' ? route.query.question.slice(0, 4000) : ''
  if (question) {
    await create(question)
    // Draft only: never trigger a paid LLM request without a deliberate send.
    if (currentId.value) await router.replace({ path: '/agent' })
  }
})
</script>
<style scoped>
.research-room { display:grid; grid-template-columns:245px minmax(0,1fr); grid-template-rows:minmax(0,1fr); max-width:1360px; margin:30px auto; border:1px solid #30353c; border-radius:8px; overflow:hidden; min-height:670px; height:calc(100vh - 150px); background:#0f1216; }
.research-sidebar { min-width:0; min-height:0; display:flex; flex-direction:column; background:#14181d; padding:26px 18px 20px; border-right:1px solid #30353c; }
.research-brand { display:flex; align-items:center; gap:12px; font-size:9px; letter-spacing:1px; color:#c0c5cc; margin-bottom:28px; }
.research-brand>span { font-size:31px; color:#deb397; }
.research-brand small { display:block; font-size:9px; color:#8d97a3; margin-top:7px; letter-spacing:.5px; }
.research-new { padding:12px; border-radius:5px; border:1px solid #785640; color:#ebc6b0; background:#2a221c; font-size:12px!important; }
.research-session-list { flex:1; min-height:0; overflow-y:auto; margin:20px -5px 12px; scrollbar-width:thin; }
.research-session { display:flex; align-items:center; border:1px solid transparent; border-radius:5px; margin-bottom:7px; min-width:0; }
.research-session.active { border-color:#3e4249; background:#20252b; }
.session-select { flex:1; min-width:0; border:0; color:#b6bdc7; text-align:left; background:none; padding:12px 10px; font-size:12px!important; }
.session-select span { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.session-select small { display:block; margin-top:8px; font-size:9px; color:#86929f; }
.session-delete { padding:12px 10px; border:0; color:#aaa; background:none; }
.back-to-reading { color:#baa08d; font-size:11px; margin-top:12px; }
.desk-note { color:#939da9; font-size:10px; line-height:1.9; }
.desk-error { padding:14px; background:#2b201c; border:1px solid #6b4736; border-radius:5px; color:#e4b79c; font-size:12px; line-height:1.9; margin:15px 0; }
.desk-error button { background:none; border:0; color:#eee; text-decoration:underline; margin-left:8px; font-size:11px!important; }
.research-main { min-width:0; min-height:0; display:flex; flex-direction:column; }
.research-header { padding:23px 34px; border-bottom:1px solid #2b3036; display:flex; gap:20px; align-items:center; justify-content:space-between; flex-shrink:0; }
.research-header>div { min-width:0; }
.research-header h1 { margin:7px 0 0; font-size:17px; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.research-badge { color:#c5a48e; border:1px solid #584433; border-radius:4px; padding:5px 8px; font-size:10px; flex-shrink:0; }
.research-messages { flex:1; min-height:0; overflow-y:auto; padding:12px 40px 20px; scrollbar-width:thin; }
.research-message { padding:24px 0; border-bottom:1px solid #282d33; }
.research-author { display:flex; gap:20px; align-items:center; color:#cdb6a6; font-size:12px; margin-bottom:14px; font-weight:550; }
.research-author time { margin-left:auto; font-size:9px; font-weight:400; color:#919aa6; }
.user-message-text { color:#d9dde2; background:#1d232b; border:1px solid #343c47; border-radius:7px; padding:16px 19px; font-size:14px; line-height:1.8; margin:0; white-space:pre-wrap; overflow-wrap:anywhere; }
.research-progress { color:#d6b39b; font-size:12px; padding:20px 0; line-height:1.8; }
.research-composer { margin:10px 32px 16px; border:1px solid #46413c; border-radius:8px; background:#191c20; padding:14px; flex-shrink:0; }
.research-composer textarea { width:100%; resize:vertical; max-height:140px; min-height:54px; background:none; border:0; outline:none; color:#e3e6ea; font:inherit; font-size:13px; line-height:1.8; }
.research-composer:focus-within { border-color:#b98967; }
.research-composer textarea::placeholder { color:#8e98a5; }
.composer-controls { display:flex; align-items:center; justify-content:space-between; gap:16px; margin-top:9px; }
.composer-controls span { color:#929ba6; font-size:9px; }
.composer-controls button { background:#dfc6b3; color:#241d19; font-size:12px!important; border:0; border-radius:5px; padding:9px 17px; white-space:nowrap; }
.research-composer>p { margin:10px 0 0; color:#939ca7; font-size:9px; line-height:1.7; }
.research-welcome { margin:auto; padding:35px; width:100%; max-width:620px; overflow-y:auto; }
.research-symbol { display:block; font-size:52px; color:#d6ad90; margin-bottom:18px; }
.research-welcome h2 { font-size:44px; line-height:1.4; font-weight:500; letter-spacing:-1px; margin:18px 0; }
.research-welcome h2 span { color:#9ca3ad; }
.research-welcome>p:not(.eyebrow),.research-empty>p { color:#99a3b0; font-size:13px; line-height:1.9; }
.research-welcome .fnh-button { margin-top:18px; }
.research-prompts { display:grid; gap:9px; margin-top:25px; }
.research-prompts button { display:flex; justify-content:space-between; gap:15px; text-align:left; border:1px solid #343a43; border-radius:6px; background:#171d24; color:#b6c0cd; font-size:11px!important; padding:13px; line-height:1.7; }
.research-empty { padding:30px 0; max-width:600px; margin:auto; }
.research-empty h2 { font-size:23px; font-weight:500; }
@media (max-width:1400px) { .research-room { margin:24px 28px; } }
@media (max-width:800px) {
  .research-room { display:flex; flex-direction:column; height:auto; min-height:calc(100vh - 120px); margin:16px; }
  .research-sidebar { padding:14px; border-right:0; border-bottom:1px solid #30353c; }
  .research-brand,.research-sidebar>.desk-note { display:none; }
  .research-new { align-self:flex-start; }
  .research-session-list { display:flex; gap:7px; overflow-x:auto; margin:12px 0 0; }
  .research-session { flex-shrink:0; max-width:190px; min-width:130px; margin:0; }
  .session-select small { display:none; }
  .research-header { padding:20px; }
  .research-header .eyebrow { font-size:8px; }
  .research-header h1 { font-size:15px; }
  .research-messages { max-height:60vh; min-height:200px; padding:5px 20px 20px; }
  .research-composer { margin:10px 14px 14px; padding:12px; }
  .research-welcome { padding:28px 22px; }
  .research-welcome h2 { font-size:35px; }
  .research-empty h2 { font-size:20px; }
  .composer-controls span { max-width:170px; line-height:1.7; }
}
</style>


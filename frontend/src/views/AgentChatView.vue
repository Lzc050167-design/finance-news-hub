<template>
  <div class="agent-chat-view">
    <!-- Mobile sidebar toggle -->
    <button class="sidebar-toggle" @click="sidebarOpen = !sidebarOpen" aria-label="切换对话列表">
      <el-icon :size="18"><ChatLineSquare /></el-icon>
    </button>

    <!-- Overlay backdrop on mobile -->
    <div v-if="sidebarOpen" class="sidebar-overlay" @click="sidebarOpen = false"></div>

    <div class="chat-sidebar" :class="{ open: sidebarOpen }">
      <div class="sidebar-header">
        <el-button type="primary" class="new-session-btn" @click="handleNewSession">
          <el-icon><Plus /></el-icon>
          新建对话
        </el-button>
        <button class="sidebar-close" @click="sidebarOpen = false" aria-label="关闭">
          <el-icon><Close /></el-icon>
        </button>
      </div>
      <div class="session-list">
        <div
          v-for="session in sessions"
          :key="session.id"
          :class="['session-item', { active: currentSessionId === session.id }]"
          @click="selectSession(session.id)"
        >
          <span class="session-title">{{ session.title || '新对话' }}</span>
          <el-button
            type="danger"
            size="small"
            text
            @click.stop="handleDeleteSession(session.id)"
          >
            <el-icon><Delete /></el-icon>
          </el-button>
        </div>
        <el-empty v-if="sessions.length === 0" description="暂无对话" :image-size="60" />
      </div>
    </div>

    <div class="chat-main">
      <template v-if="currentSessionId">
        <div v-loading="loadingMessages" class="message-list" ref="messageListRef">
          <div
            v-for="msg in messages"
            :key="msg.id"
            :class="['message-item', msg.role]"
          >
            <div class="message-avatar">
              <el-icon v-if="msg.role === 'user'" :size="20"><User /></el-icon>
              <el-icon v-else :size="20"><Monitor /></el-icon>
            </div>
            <div class="message-body">
              <div class="message-content">{{ msg.content }}</div>
              <div v-if="msg.role === 'assistant' && msg.tool_calls && msg.tool_calls.length > 0" class="tool-calls">
                <el-icon :size="12"><Search /></el-icon>
                <span>已使用工具: {{ msg.tool_calls.map((tc: any) => tc.name).join(', ') }}</span>
              </div>
              <div v-if="msg.citations && msg.citations.length > 0" class="citations">
                <div class="citations-label">引用来源:</div>
                <div v-for="citation in msg.citations" :key="citation.index" class="citation-item">
                  <el-link type="primary" :href="citation.url" target="_blank">
                    [{{ citation.index }}] {{ citation.title }}
                  </el-link>
                  <span class="citation-source">{{ citation.source }}</span>
                </div>
              </div>
              <div class="message-time">{{ formatTime(msg.created_at) }}</div>
            </div>
          </div>
          <div v-if="isSending" class="message-item assistant">
            <div class="message-avatar">
              <el-icon :size="20"><Monitor /></el-icon>
            </div>
            <div class="message-body">
              <div class="message-content typing-indicator">
                <span></span><span></span><span></span>
              </div>
            </div>
          </div>
        </div>

        <div class="chat-input-area">
          <el-input
            v-model="inputMessage"
            type="textarea"
            :rows="2"
            placeholder="输入消息..."
            :disabled="isSending"
            @keydown.enter.exact.prevent="handleSend"
          />
          <el-button
            type="primary"
            :disabled="!inputMessage.trim() || isSending"
            :loading="isSending"
            @click="handleSend"
          >
            发送
          </el-button>
        </div>
      </template>
      <el-empty v-else description="请选择或创建一个对话" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { Plus, Delete, User, Monitor, Search, ChatLineSquare, Close } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getSessions, createSession, getMessages, chat, deleteSession } from '@/api/agent'
import type { AgentSession, AgentMessage } from '@/types'

const sessions = ref<AgentSession[]>([])
const currentSessionId = ref<number | null>(null)
const messages = ref<AgentMessage[]>([])
const inputMessage = ref('')
const isSending = ref(false)
const loadingMessages = ref(false)
const messageListRef = ref<HTMLElement>()
const sidebarOpen = ref(false)

async function fetchSessions() {
  try {
    const response = await getSessions()
    sessions.value = response.data
  } catch (error) {
    console.error('Failed to fetch sessions:', error)
  }
}

async function handleNewSession() {
  try {
    const response = await createSession()
    sessions.value.unshift(response.data)
    currentSessionId.value = response.data.id
    messages.value = []
    sidebarOpen.value = false
  } catch (error) {
    ElMessage.error('创建对话失败')
    console.error('Failed to create session:', error)
  }
}

async function selectSession(sessionId: number) {
  currentSessionId.value = sessionId
  sidebarOpen.value = false
  loadingMessages.value = true
  try {
    const response = await getMessages(sessionId)
    messages.value = response.data
    await nextTick()
    scrollToBottom()
  } catch (error) {
    console.error('Failed to fetch messages:', error)
  } finally {
    loadingMessages.value = false
  }
}

async function handleSend() {
  if (!inputMessage.value.trim() || !currentSessionId.value) return

  const userMessage = inputMessage.value.trim()
  inputMessage.value = ''
  isSending.value = true

  const tempUserMsg: AgentMessage = {
    id: Date.now(),
    session_id: currentSessionId.value,
    role: 'user',
    content: userMessage,
    citations: [],
    used_tools: [],
    created_at: new Date().toISOString()
  }
  messages.value.push(tempUserMsg)
  await nextTick()
  scrollToBottom()

  try {
    const response = await chat(currentSessionId.value, { message: userMessage })
    const data = response.data
    const assistantMsg: AgentMessage = {
      id: data.message_id,
      role: 'assistant',
      content: data.content,
      citations: data.citations || [],
      tool_calls: data.tool_calls || [],
      token_usage: data.token_usage,
      created_at: new Date().toISOString()
    }
    messages.value.push(assistantMsg)
    await nextTick()
    scrollToBottom()
  } catch (error) {
    ElMessage.error('发送消息失败')
    console.error('Failed to send message:', error)
  } finally {
    isSending.value = false
  }
}

async function handleDeleteSession(sessionId: number) {
  try {
    await ElMessageBox.confirm('确定要删除这个对话吗？', '确认删除', { type: 'warning' })
    await deleteSession(sessionId)
    sessions.value = sessions.value.filter(s => s.id !== sessionId)
    if (currentSessionId.value === sessionId) {
      currentSessionId.value = null
      messages.value = []
    }
    ElMessage.success('对话已删除')
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除对话失败')
      console.error('Failed to delete session:', error)
    }
  }
}

function scrollToBottom() {
  if (messageListRef.value) {
    messageListRef.value.scrollTop = messageListRef.value.scrollHeight
  }
}

function formatTime(dateStr: string): string {
  const date = new Date(dateStr)
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit'
  })
}

onMounted(() => {
  fetchSessions()
})
</script>

<style scoped>
.agent-chat-view {
  display: flex;
  height: calc(100vh - 160px);
  gap: 0;
  border: 1px solid rgba(148,163,184,0.08);
  border-radius: 4px;
  overflow: hidden;
  position: relative;
}

/* Sidebar toggle — hidden on desktop */
.sidebar-toggle {
  display: none;
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 20;
  background: #0e1223;
  border: 1px solid rgba(148,163,184,0.08);
  border-radius: 8px;
  padding: 8px;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0,0,0,.3);
  color: #22c55e;
}

/* Overlay backdrop — hidden on desktop */
.sidebar-overlay {
  display: none;
  position: absolute;
  inset: 0;
  background: rgba(0,0,0,.5);
  z-index: 29;
}

.chat-sidebar {
  width: 260px;
  border-right: 1px solid rgba(148,163,184,0.08);
  display: flex;
  flex-direction: column;
  background: #0a0e1a;
}

.sidebar-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 12px 0;
}

.sidebar-close {
  display: none;
  background: none;
  border: none;
  cursor: pointer;
  padding: 4px;
  color: #475569;
  margin-left: auto;
}

.new-session-btn {
  flex: 1;
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 8px;
}

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 4px;
  cursor: pointer;
  margin-bottom: 4px;
  transition: background .25s cubic-bezier(.16,1,.3,1);
  color: #94a3b8;
}

.session-item:hover {
  background: #151b30;
}

.session-item.active {
  background: rgba(34,197,94,0.1);
  color: #22c55e;
}

.session-title {
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: #0e1223;
}

.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.message-item {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
}

.message-item.user {
  flex-direction: row-reverse;
}

.message-avatar {
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: rgba(34,197,94,0.15);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #22c55e;
}

.message-item.user .message-avatar {
  background: rgba(34,197,94,0.15);
  color: #22c55e;
}

.message-body {
  max-width: 70%;
}

.message-content {
  padding: 12px 16px;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.message-item.user .message-content {
  background: rgba(34,197,94,0.1);
  color: #f1f5f9;
}

.message-item.assistant .message-content {
  background: rgba(15,23,42,0.6);
  color: #f1f5f9;
}

.tool-calls {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 6px;
  padding: 4px 8px;
  font-size: 12px;
  color: #475569;
  background: rgba(34,197,94,0.08);
  border-radius: 4px;
  width: fit-content;
}

.citations {
  margin-top: 8px;
  padding: 8px 12px;
  background: rgba(15,23,42,0.45);
  border-radius: 4px;
  border: 1px solid rgba(148,163,184,0.08);
}

.citations-label {
  font-size: 12px;
  color: #475569;
  margin-bottom: 4px;
}

.citation-item {
  font-size: 13px;
  margin-bottom: 4px;
  color: #94a3b8;
}

.citation-source {
  color: #475569;
  font-size: 12px;
  margin-left: 8px;
}

.message-time {
  font-size: 11px;
  color: #334155;
  margin-top: 4px;
}

.typing-indicator {
  display: flex;
  gap: 4px;
  align-items: center;
  padding: 16px;
}

.typing-indicator span {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #22c55e;
  animation: typing 1.4s infinite ease-in-out;
}

.typing-indicator span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-indicator span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% { transform: translateY(0); }
  30% { transform: translateY(-4px); }
}

.chat-input-area {
  display: flex;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid rgba(148,163,184,0.08);
  background: #0e1223;
  align-items: flex-end;
}

.chat-input-area .el-textarea {
  flex: 1;
}

/* ---- Mobile responsive ---- */
@media (max-width: 768px) {
  .agent-chat-view {
    height: calc(100vh - 120px);
    border-radius: 0;
    border-left: none;
    border-right: none;
  }

  .sidebar-toggle {
    display: block;
  }

  .sidebar-overlay {
    display: block;
  }

  .chat-sidebar {
    position: absolute;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 30;
    transform: translateX(-100%);
    transition: transform 0.3s ease;
    box-shadow: none;
    width: 260px;
    background: #0a0e1a;
  }

  .chat-sidebar.open {
    transform: translateX(0);
    box-shadow: 4px 0 20px rgba(0,0,0,.4);
  }

  .sidebar-close {
    display: block;
  }

  .message-body {
    max-width: 85%;
  }

  .message-list {
    padding: 12px 10px;
  }

  .chat-input-area {
    padding: 10px 10px;
    gap: 6px;
  }

  .message-content {
    padding: 10px 12px;
    font-size: 14px;
  }

  .message-avatar {
    width: 30px;
    height: 30px;
  }

  .message-item {
    gap: 8px;
    margin-bottom: 16px;
  }

  .citations {
    padding: 6px 8px;
  }

  .citation-item {
    font-size: 12px;
  }
}

/* Small mobile */
@media (max-width: 480px) {
  .agent-chat-view {
    height: calc(100vh - 108px);
  }

  .chat-sidebar {
    width: 240px;
  }

  .message-content {
    padding: 8px 10px;
    font-size: 13px;
    line-height: 1.5;
  }

  .message-body {
    max-width: 88%;
  }

  .chat-input-area {
    padding: 8px 8px;
  }

  .chat-input-area .el-button {
    padding: 8px 12px;
  }
}
</style>

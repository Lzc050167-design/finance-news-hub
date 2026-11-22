<template>
  <div class="messages-view">
    <el-card class="messages-card">
      <template #header>
        <div class="messages-header">
          <span>私信</span>
          <el-badge :value="totalUnread" :hidden="totalUnread === 0" type="danger">
            <el-button text @click="fetchConversations">
              <el-icon><Refresh /></el-icon>
            </el-button>
          </el-badge>
        </div>
      </template>

      <!-- Conversation list -->
      <div v-if="!selectedPartner" class="conversation-list">
        <div
          v-for="conv in conversations"
          :key="conv.partner_id"
          class="conversation-item"
          @click="selectConversation(conv)"
        >
          <div class="conv-avatar">
            <el-icon :size="32"><User /></el-icon>
          </div>
          <div class="conv-info">
            <div class="conv-name">{{ conv.partner_username }}</div>
            <div class="conv-last-msg">{{ truncate(conv.last_message_content, 50) }}</div>
          </div>
          <div class="conv-meta">
            <span class="conv-time" v-if="conv.last_message_at">
              {{ formatTime(conv.last_message_at) }}
            </span>
            <el-badge
              v-if="conv.unread_count > 0"
              :value="conv.unread_count"
              type="danger"
              :max="99"
            />
          </div>
        </div>
        <el-empty v-if="conversations.length === 0" description="暂无私信" />
      </div>

      <!-- Chat view -->
      <div v-else class="chat-view">
        <div class="chat-header">
          <el-button text @click="selectedPartner = null">
            <el-icon><ArrowLeft /></el-icon>
            返回
          </el-button>
          <span class="chat-partner-name">{{ selectedPartner.username }}</span>
        </div>

        <div class="chat-messages" ref="messagesContainer">
          <div
            v-for="msg in messages"
            :key="msg.id"
            class="message-item"
            :class="{ 'message-sent': msg.sender_id === authStore.user?.id }"
          >
            <div class="message-bubble">
              <div class="message-content">{{ msg.content }}</div>
              <div class="message-time">{{ formatTime(msg.created_at || '') }}</div>
            </div>
          </div>
          <el-empty v-if="messages.length === 0" description="暂无消息" />
        </div>

        <div class="chat-input">
          <el-input
            v-model="newMessage"
            type="textarea"
            :rows="2"
            placeholder="输入消息..."
            maxlength="1000"
            @keydown.enter.exact.prevent="handleSend"
          />
          <el-button
            type="primary"
            @click="handleSend"
            :loading="sending"
            :disabled="!newMessage.trim()"
          >
            发送
          </el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { User, Refresh, ArrowLeft } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { getConversations, getConversation, sendMessage, getUnreadCount } from '@/api/messages'
import { useAuthStore } from '@/stores/auth'
import { utcDate } from '@/utils/reading'
import type { Conversation, Message } from '@/types'

const authStore = useAuthStore()

const conversations = ref<Conversation[]>([])
const messages = ref<Message[]>([])
const selectedPartner = ref<{ id: number; username: string } | null>(null)
const newMessage = ref('')
const sending = ref(false)
const totalUnread = ref(0)
const messagesContainer = ref<HTMLElement | null>(null)

async function fetchConversations() {
  try {
    const [convResp, unreadResp] = await Promise.all([
      getConversations(),
      getUnreadCount(),
    ])
    conversations.value = convResp.data
    totalUnread.value = unreadResp.data.count
  } catch (error) {
    console.error('Failed to fetch conversations:', error)
  }
}

async function selectConversation(conv: Conversation) {
  selectedPartner.value = {
    id: conv.partner_id,
    username: conv.partner_username,
  }
  await fetchMessages(conv.partner_id)
}

async function fetchMessages(userId: number) {
  try {
    const resp = await getConversation(userId)
    messages.value = resp.data
    await nextTick()
    scrollToBottom()
  } catch (error) {
    console.error('Failed to fetch messages:', error)
  }
}

async function handleSend() {
  if (!newMessage.value.trim() || !selectedPartner.value) return
  sending.value = true
  try {
    await sendMessage(selectedPartner.value.id, newMessage.value.trim())
    newMessage.value = ''
    await fetchMessages(selectedPartner.value.id)
    await fetchConversations()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '发送失败')
  } finally {
    sending.value = false
  }
}

function scrollToBottom() {
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

function truncate(str: string, len: number): string {
  if (!str) return ''
  return str.length > len ? str.substring(0, len) + '...' : str
}

function formatTime(dateStr: string): string {
  if (!dateStr) return ''
  // Database timestamps are UTC without timezone; parse as UTC.
  const date = utcDate(dateStr)
  if (!date) return ''
  const now = new Date()
  const diff = now.getTime() - date.getTime()
  const minutes = Math.floor(diff / 60000)
  const hours = Math.floor(diff / 3600000)
  const days = Math.floor(diff / 86400000)

  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes}分钟前`
  if (hours < 24) return `${hours}小时前`
  if (days < 7) return `${days}天前`
  return date.toLocaleDateString('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit' })
}

onMounted(() => {
  fetchConversations()
})
</script>

<style scoped>
.messages-view {
  max-width: 800px;
  margin: 0 auto;
}

.messages-card {
  min-height: 600px;
}

.messages-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.conversation-list {
  display: flex;
  flex-direction: column;
}

.conversation-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.2s;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
}

.conversation-item:hover {
  background: rgba(34, 197, 94, 0.05);
}

.conversation-item.active {
  background: rgba(34, 197, 94, 0.1);
}

.conv-avatar {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: rgba(34, 197, 94, 0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #22c55e;
  flex-shrink: 0;
}

.conv-info {
  flex: 1;
  min-width: 0;
}

.conv-name {
  font-size: 15px;
  font-weight: 600;
  color: #f1f5f9;
  margin-bottom: 4px;
}

.conv-last-msg {
  font-size: 13px;
  color: #64748b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.conv-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}

.conv-time {
  font-size: 12px;
  color: #475569;
}

.chat-view {
  display: flex;
  flex-direction: column;
  height: 600px;
}

.chat-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.08);
  margin-bottom: 16px;
}

.chat-partner-name {
  font-size: 16px;
  font-weight: 600;
  color: #f1f5f9;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.message-item {
  display: flex;
  justify-content: flex-start;
}

.message-item.message-sent {
  justify-content: flex-end;
}

.message-bubble {
  max-width: 70%;
  padding: 10px 14px;
  border-radius: 12px;
  background: rgba(15, 23, 42, 0.6);
  color: #f1f5f9;
}

.message-content {
  font-size: 14px;
  line-height: 1.5;
  word-break: break-word;
}

.message-time {
  font-size: 11px;
  color: #64748b;
  margin-top: 4px;
  text-align: right;
}

.chat-input {
  display: flex;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(148, 163, 184, 0.08);
}

.chat-input .el-textarea {
  flex: 1;
}

.chat-input .el-button {
  align-self: flex-end;
}

@media (max-width: 768px) {
  .messages-card {
    min-height: 500px;
  }
  .chat-view {
    height: 500px;
  }
}
</style>

<template>
  <span class="user-action-anchor">
    <span v-if="isSelf" class="user-nickname-self">{{ username }}</span>
    <el-popover
      v-else
      v-model:visible="menuVisible"
      trigger="click"
      placement="bottom-start"
      :width="248"
      :show-arrow="false"
      :popper-style="{ background: '#181f2a', borderColor: '#64748b', color: '#f8fafc' }"
      @show="onMenuShow"
    >
      <template #reference>
        <button
          type="button"
          class="user-nickname"
          :aria-label="`${username}的用户操作`"
          :aria-expanded="menuVisible"
          @keydown.esc="menuVisible = false"
        >{{ username }}</button>
      </template>
      <div class="user-action-menu">
        <p class="user-action-title">{{ username }}</p>
        <div class="user-action-buttons">
          <el-button class="user-action-button message-action" @click="openMessage">私信</el-button>
          <el-button
            class="user-action-button follow-action"
            :loading="followLoading || profileLoading"
            :disabled="followLoading || (authStore.isLoggedIn && (profileLoading || isFollowing === null))"
            @click="toggleFollow"
          >{{ isFollowing ? '取消关注' : '关注' }}</el-button>
        </div>
        <p v-if="profileError" class="user-action-hint" role="status">关注状态加载失败，请关闭后重试</p>
        <p v-else-if="!authStore.isLoggedIn" class="user-action-hint">登录后即可私信和关注</p>
      </div>
    </el-popover>
    <el-dialog
      v-model="messageVisible"
      :title="`私信给 ${username}`"
      width="min(440px, calc(100vw - 32px))"
      append-to-body
      class="user-message-dialog"
      :close-on-click-modal="false"
      :close-on-press-escape="!sending"
      :show-close="!sending"
      @closed="messageContent = ''"
    >
      <el-input
        v-model="messageContent"
        type="textarea"
        :rows="5"
        :maxlength="1000"
        :disabled="sending"
        show-word-limit
        placeholder="输入私信内容…"
        :aria-label="`给 ${username} 的私信内容`"
      />
      <template #footer>
        <el-button class="user-action-button cancel-action" :disabled="sending" @click="messageVisible = false">取消</el-button>
        <el-button
          class="user-action-button message-action"
          :loading="sending"
          :disabled="sending || !messageContent.trim()"
          @click="submitMessage"
        >发送私信</el-button>
      </template>
    </el-dialog>
  </span>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { followUser, getUserProfile, unfollowUser } from '@/api/users'
import { sendMessage } from '@/api/messages'

const props = defineProps<{ userId: number; username: string }>()
const instanceId = `user-action-menu-${Date.now()}-${Math.random().toString(36).slice(2)}`
const authStore = useAuthStore()
const router = useRouter()
const isSelf = computed(() => authStore.user?.id === props.userId)
const menuVisible = ref(false)
const isFollowing = ref<boolean | null>(null)
const profileLoading = ref(false)
const profileError = ref(false)
const followLoading = ref(false)
const messageVisible = ref(false)
const messageContent = ref('')
const sending = ref(false)

function requireLogin(): boolean {
  if (authStore.isLoggedIn) return true
  menuVisible.value = false
  ElMessage.info('请先登录后再私信或关注')
  router.push('/login')
  return false
}

function onMenuShow() {
  document.dispatchEvent(new CustomEvent('fnh-user-action-menu-opened', { detail: instanceId }))
  loadFollowState()
}

function closeOtherMenus(event: Event) {
  if ((event as CustomEvent).detail !== instanceId) menuVisible.value = false
}

onMounted(() => document.addEventListener('fnh-user-action-menu-opened', closeOtherMenus))
onUnmounted(() => document.removeEventListener('fnh-user-action-menu-opened', closeOtherMenus))

async function loadFollowState() {
  if (!authStore.isLoggedIn || isSelf.value || followLoading.value) return
  profileLoading.value = true
  profileError.value = false
  isFollowing.value = null
  try {
    const { data } = await getUserProfile(props.userId)
    isFollowing.value = data.is_following
  } catch {
    profileError.value = true
  } finally {
    profileLoading.value = false
  }
}

async function toggleFollow() {
  if (!requireLogin() || isSelf.value || followLoading.value || profileLoading.value || isFollowing.value === null) return
  followLoading.value = true
  const wasFollowing = isFollowing.value
  try {
    if (wasFollowing) await unfollowUser(props.userId)
    else await followUser(props.userId)
    isFollowing.value = !wasFollowing
    ElMessage.success(wasFollowing ? '已取消关注' : '关注成功')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '操作失败，请重试')
  } finally {
    followLoading.value = false
  }
}

function openMessage() {
  if (!requireLogin() || isSelf.value) return
  menuVisible.value = false
  messageVisible.value = true
}

async function submitMessage() {
  const content = messageContent.value.trim()
  if (!content || sending.value || !requireLogin() || isSelf.value) return
  sending.value = true
  try {
    await sendMessage(props.userId, content)
    ElMessage.success('私信发送成功')
    messageVisible.value = false
    messageContent.value = ''
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '发送失败，请重试')
  } finally {
    sending.value = false
  }
}
</script>

<style scoped>
.user-action-anchor {
  display: inline-flex;
  max-width: 100%;
}

.user-nickname,
.user-nickname-self {
  overflow-wrap: anywhere;
}

.user-nickname {
  padding: 3px 0;
  border: 0;
  border-radius: 3px;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  text-decoration: underline;
  text-decoration-style: dotted;
  text-underline-offset: 4px;
}

.user-nickname:hover {
  text-decoration-style: solid;
}

.user-nickname:focus-visible,
.user-action-button:focus-visible {
  outline: 2px solid #f8c18c;
  outline-offset: 3px;
}

.user-action-title {
  margin: 0 0 12px;
  color: #f8fafc;
  font-size: 15px;
  font-weight: 700;
  overflow-wrap: anywhere;
}

.user-action-buttons {
  display: flex;
  gap: 10px;
}

.user-action-buttons .user-action-button {
  flex: 1;
  margin: 0;
}

.user-action-button.el-button {
  min-height: 44px;
  padding: 10px 14px;
  font-size: 15px;
  font-weight: 700;
  border-radius: 8px;
  box-shadow: none !important;
  opacity: 1;
}

.message-action.el-button {
  color: #ffffff !important;
  background: #1d4ed8 !important;
  border-color: #93b4ff !important;
}

.message-action.el-button:hover:not(:disabled) {
  background: #1e40af !important;
}

.follow-action.el-button {
  color: #20150b !important;
  background: #f8c18c !important;
  border-color: #f8c18c !important;
}

.follow-action.el-button:hover:not(:disabled) {
  background: #ffdab5 !important;
}

.cancel-action.el-button {
  color: #f8fafc !important;
  background: #334155 !important;
  border-color: #94a3b8 !important;
}

.user-action-button.el-button:disabled {
  color: #e2e8f0 !important;
  background: #334155 !important;
  border-color: #64748b !important;
  cursor: not-allowed;
}

.user-action-hint {
  margin: 10px 0 0;
  color: #cbd5e1;
  font-size: 13px;
  line-height: 1.5;
}

:global(.user-message-dialog .el-dialog__title) {
  color: #f8fafc !important;
  overflow-wrap: anywhere;
}

:global(.user-message-dialog .el-textarea__inner) {
  background: #111827;
  color: #f8fafc !important;
}

:global(.user-message-dialog .el-input__count) {
  background: #111827;
  color: #cbd5e1;
}
</style>

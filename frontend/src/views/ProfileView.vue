<template>
  <div class="profile-view" v-loading="loading">
    <template v-if="profile">
      <el-card class="profile-card">
        <div class="profile-header">
          <div class="profile-avatar">
            <el-icon :size="48"><User /></el-icon>
          </div>
          <div class="profile-info">
            <h1 class="profile-username">{{ profile.username }}</h1>
            <div class="profile-meta">
              <el-tag :type="profile.role === 'admin' ? 'danger' : 'info'" size="small">
                {{ profile.role === 'admin' ? '管理员' : '用户' }}
              </el-tag>
              <span class="meta-text" v-if="profile.created_at">
                注册于 {{ formatDate(profile.created_at) }}
              </span>
            </div>
          </div>
          <div class="profile-actions">
            <template v-if="authStore.isLoggedIn && authStore.user?.id !== profile.id">
              <el-button
                v-if="!profile.is_following"
                type="primary"
                @click="handleFollow"
                :loading="followLoading"
              >
                关注
              </el-button>
              <el-button
                v-else
                type="default"
                @click="handleUnfollow"
                :loading="followLoading"
              >
                已关注
              </el-button>
              <el-button type="success" plain @click="showMessageDialog = true">
                发私信
              </el-button>
            </template>
          </div>
        </div>

        <el-divider />

        <div class="profile-stats">
          <div class="stat-item">
            <span class="stat-value">{{ profile.followers_count }}</span>
            <span class="stat-label">关注者</span>
          </div>
          <div class="stat-item">
            <span class="stat-value">{{ profile.following_count }}</span>
            <span class="stat-label">正在关注</span>
          </div>
        </div>
      </el-card>

      <!-- Followers list -->
      <el-card class="followers-card" v-if="profile.followers_count > 0">
        <template #header>
          <span>关注者</span>
        </template>
        <div class="user-list">
          <div v-for="user in followers" :key="user.id" class="user-list-item">
            <el-icon><User /></el-icon>
            <router-link :to="`/profile/${user.id}`" class="user-link">
              {{ user.username }}
            </router-link>
          </div>
        </div>
      </el-card>

      <!-- Following list -->
      <el-card class="following-card" v-if="profile.following_count > 0">
        <template #header>
          <span>正在关注</span>
        </template>
        <div class="user-list">
          <div v-for="user in followingList" :key="user.id" class="user-list-item">
            <el-icon><User /></el-icon>
            <router-link :to="`/profile/${user.id}`" class="user-link">
              {{ user.username }}
            </router-link>
          </div>
        </div>
      </el-card>
    </template>

    <el-empty v-if="!loading && !profile" description="用户不存在" />

    <!-- Send message dialog -->
    <el-dialog
      v-model="showMessageDialog"
      title="发送私信"
      width="500px"
    >
      <el-input
        v-model="messageContent"
        type="textarea"
        :rows="4"
        placeholder="输入私信内容..."
        maxlength="1000"
        show-word-limit
      />
      <template #footer>
        <el-button @click="showMessageDialog = false">取消</el-button>
        <el-button
          type="primary"
          @click="handleSendMessage"
          :loading="sending"
          :disabled="!messageContent.trim()"
        >
          发送
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { User } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { getUserProfile, followUser, unfollowUser, getFollowers, getFollowing } from '@/api/users'
import { sendMessage } from '@/api/messages'
import { useAuthStore } from '@/stores/auth'
import { utcDate } from '@/utils/reading'
import type { UserProfile } from '@/types'

const route = useRoute()
const authStore = useAuthStore()

const loading = ref(true)
const profile = ref<UserProfile | null>(null)
const followers = ref<any[]>([])
const followingList = ref<any[]>([])
const followLoading = ref(false)
const showMessageDialog = ref(false)
const messageContent = ref('')
const sending = ref(false)

const userId = Number(route.params.id)

async function fetchProfile() {
  loading.value = true
  try {
    const resp = await getUserProfile(userId)
    profile.value = resp.data
    // Fetch followers and following
    if (profile.value.followers_count > 0) {
      const followersResp = await getFollowers(userId, 10)
      followers.value = followersResp.data.items
    }
    if (profile.value.following_count > 0) {
      const followingResp = await getFollowing(userId, 10)
      followingList.value = followingResp.data.items
    }
  } catch (error) {
    console.error('Failed to fetch profile:', error)
  } finally {
    loading.value = false
  }
}

async function handleFollow() {
  followLoading.value = true
  try {
    await followUser(userId)
    ElMessage.success('关注成功')
    await fetchProfile()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '关注失败')
  } finally {
    followLoading.value = false
  }
}

async function handleUnfollow() {
  followLoading.value = true
  try {
    await unfollowUser(userId)
    ElMessage.success('已取消关注')
    await fetchProfile()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '取消关注失败')
  } finally {
    followLoading.value = false
  }
}

async function handleSendMessage() {
  if (!messageContent.value.trim()) return
  sending.value = true
  try {
    await sendMessage(userId, messageContent.value.trim())
    ElMessage.success('私信发送成功')
    messageContent.value = ''
    showMessageDialog.value = false
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '发送失败')
  } finally {
    sending.value = false
  }
}

function formatDate(dateStr: string): string {
  const date = utcDate(dateStr)
  if (!date) return ''
  return date.toLocaleDateString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
}

onMounted(() => {
  fetchProfile()
})
</script>

<style scoped>
.profile-view {
  max-width: 800px;
  margin: 0 auto;
}

.profile-card {
  margin-bottom: 20px;
}

.profile-header {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}

.profile-avatar {
  width: 80px;
  height: 80px;
  border-radius: 50%;
  background: rgba(34, 197, 94, 0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #22c55e;
  flex-shrink: 0;
}

.profile-info {
  flex: 1;
  min-width: 200px;
}

.profile-username {
  font-size: 24px;
  font-weight: 700;
  color: #f1f5f9;
  margin: 0 0 8px 0;
}

.profile-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.meta-text {
  font-size: 13px;
  color: #475569;
}

.profile-actions {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.profile-stats {
  display: flex;
  gap: 40px;
  justify-content: center;
  padding: 10px 0;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #22c55e;
}

.stat-label {
  font-size: 13px;
  color: #64748b;
}

.followers-card,
.following-card {
  margin-bottom: 20px;
}

.user-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.user-list-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: rgba(15, 23, 42, 0.3);
  border-radius: 8px;
  transition: background 0.2s;
}

.user-list-item:hover {
  background: rgba(34, 197, 94, 0.05);
}

.user-link {
  color: #f1f5f9;
  text-decoration: none;
  font-size: 14px;
}

.user-link:hover {
  color: #22c55e;
}

@media (max-width: 768px) {
  .profile-header {
    flex-direction: column;
    text-align: center;
  }
  .profile-info {
    text-align: center;
  }
  .profile-meta {
    justify-content: center;
  }
  .profile-actions {
    justify-content: center;
  }
  .profile-stats {
    gap: 24px;
  }
}
</style>

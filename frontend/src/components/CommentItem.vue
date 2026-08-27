<template>
  <div class="comment-item" :class="{ 'comment-reply': comment.parent_id }">
    <div class="comment-header">
      <span class="comment-author">{{ comment.username || comment.user?.username || '匿名用户' }}</span>
      <span v-if="comment.reply_to_username" class="reply-to">
        回复 <router-link :to="`/profile/${comment.reply_to_user_id}`" class="reply-link">
          {{ comment.reply_to_username }}
        </router-link>
      </span>
      <span class="comment-time">{{ formatDate(comment.created_at) }}</span>
      <el-button
        v-if="canDelete"
        type="danger"
        size="small"
        text
        @click="$emit('delete', comment.id)"
      >
        删除
      </el-button>
      <el-button
        v-if="authStore.isLoggedIn"
        type="primary"
        size="small"
        text
        @click="$emit('reply', comment)"
      >
        回复
      </el-button>
    </div>
    <div class="comment-body">
      <p>{{ comment.content }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Comment } from '@/types'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{
  comment: Comment
}>()

defineEmits<{
  (e: 'delete', id: number): void
  (e: 'reply', comment: Comment): void
}>()

const authStore = useAuthStore()

const canDelete = computed(() => {
  if (!authStore.isLoggedIn) return false
  return authStore.user?.id === props.comment.user_id || authStore.isAdmin
})

function formatDate(dateStr: string | null): string {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  return date.toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}
</script>

<style scoped>
.comment-item {
  padding: 16px 0;
  border-bottom: 1px solid rgba(148,163,184,0.08);
}

.comment-item:last-child {
  border-bottom: none;
}

.comment-reply {
  padding-left: 20px;
  border-left: 2px solid rgba(34, 197, 94, 0.3);
  background: rgba(34, 197, 94, 0.02);
  margin-left: 16px;
  padding-top: 12px;
  padding-bottom: 12px;
  border-radius: 0 8px 8px 0;
}

.comment-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  flex-wrap: wrap;
}

.comment-author {
  font-weight: 600;
  color: #f1f5f9;
  font-size: 14px;
}

.reply-to {
  font-size: 13px;
  color: #64748b;
}

.reply-link {
  color: #22c55e;
  text-decoration: none;
}

.reply-link:hover {
  text-decoration: underline;
}

.comment-time {
  font-size: 12px;
  color: #475569;
}

.comment-body p {
  margin: 0;
  font-size: 14px;
  color: #94a3b8;
  line-height: 1.6;
}

@media (max-width: 768px) {
  .comment-item {
    padding: 12px 0;
  }
  .comment-reply {
    margin-left: 8px;
    padding-left: 12px;
  }
  .comment-header {
    gap: 6px;
  }
  .comment-author {
    font-size: 13px;
  }
  .comment-body p {
    font-size: 13px;
    line-height: 1.5;
  }
}
</style>

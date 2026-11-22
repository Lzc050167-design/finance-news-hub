<template>
  <div class="news-detail-view" v-loading="loading">
    <template v-if="news">
      <el-card class="detail-card">
        <!-- Title row with translate button -->
        <div class="title-row">
          <h1 class="detail-title">{{ displayTitle }}</h1>
          <el-popover
            :visible="showLangPopover"
            placement="bottom-end"
            :width="200"
            trigger="click"
            popper-class="translate-popover"
            @update:visible="showLangPopover = $event"
          >
            <template #reference>
              <el-button
                class="translate-btn"
                :type="translatedLang ? 'success' : 'default'"
                :loading="translating"
                :disabled="!news.content && !news.summary"
                size="small"
              >
                <el-icon v-if="!translating"><Promotion /></el-icon>
                {{ translatedLang ? langLabel(translatedLang) : '翻译' }}
              </el-button>
            </template>
            <div class="translate-popover-content">
              <div class="popover-title">选择目标语言</div>
              <div class="lang-grid">
                <button
                  v-for="lang in languages"
                  :key="lang.code"
                  class="lang-option"
                  :class="{ active: translatedLang === lang.code }"
                  @click="handleTranslate(lang.code)"
                  :disabled="translating"
                >
                  <span class="lang-flag">{{ lang.flag }}</span>
                  <span class="lang-name">{{ lang.name }}</span>
                </button>
              </div>
              <div v-if="translatedLang" class="popover-footer">
                <el-button size="small" text type="danger" @click="restoreOriginal">
                  恢复原文
                </el-button>
              </div>
            </div>
          </el-popover>
        </div>
        <div class="detail-meta">
          <el-tag type="info">{{ news.source_name }}</el-tag>
          <el-tag v-if="news.category_name">{{ news.category_name }}</el-tag>
          <span class="meta-text" v-if="news.author">作者: {{ news.author }}</span>
          <span class="meta-text">发布时间: {{ formatDate(news.published_at) }}</span>
        </div>
        <el-divider />
        <el-alert
          v-if="!news.content"
          :title="news.summary ? '未获取到完整正文，以下仅为来源摘要' : (news.original_url ? '正文暂不可用，请查看原文' : '正文暂不可用')"
          type="info"
          :closable="false"
          show-icon
        />
        <div class="detail-content" :class="{ 'detail-summary-fallback': !news.content }" v-if="displayContent" v-html="displayContent"></div>
        <div class="detail-content detail-summary-fallback" v-else-if="news.summary">
          <p v-for="(para, idx) in summaryParagraphs" :key="idx">{{ para }}</p>
        </div>
        <div class="detail-actions">
          <el-button v-if="news.original_url" type="primary" @click="openOriginalLink">
            查看原文
            <el-icon class="el-icon--right"><Link /></el-icon>
          </el-button>
          <div class="source-link" v-if="news.original_url">
            <span>原文链接：</span>
            <a :href="news.original_url" target="_blank" rel="noopener">{{ news.original_url }}</a>
          </div>
        </div>
      </el-card>

      <el-card class="comments-section">
        <template #header>
          <div class="comments-header">
            <span>评论 ({{ comments.length }})</span>
          </div>
        </template>

        <div v-if="authStore.isLoggedIn" class="comment-input">
          <div v-if="replyingTo" class="reply-hint">
            <span>回复 <strong>@{{ replyingTo.username }}</strong></span>
            <el-button size="small" text @click="cancelReply">取消</el-button>
          </div>
          <el-input
            v-model="newComment"
            type="textarea"
            :rows="3"
            :placeholder="replyingTo ? `回复 @${replyingTo.username}...` : '写下你的评论...'"
          />
          <el-button
            type="primary"
            :disabled="!newComment.trim()"
            :loading="submitting"
            @click="handleSubmitComment"
            style="margin-top: 8px"
          >
            {{ replyingTo ? '回复' : '发表评论' }}
          </el-button>
        </div>
        <el-alert
          v-else
          type="info"
          :closable="false"
          show-icon
        >
          <router-link to="/login">登录</router-link>
          <span>后可以发表评论</span>
        </el-alert>

        <div class="comments-list">
          <CommentItem
            v-for="comment in comments"
            :key="comment.id"
            :comment="comment"
            @delete="handleDeleteComment"
            @reply="handleReply"
          />
          <el-empty v-if="comments.length === 0" description="暂无评论" />
        </div>
      </el-card>
    </template>

    <el-empty v-if="!loading && !news" description="新闻不存在" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Link, Promotion } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DOMPurify from 'dompurify'
import { getNewsDetail, recordNewsView, translateNews } from '@/api/news'
import { getComments, createComment, deleteComment } from '@/api/comments'
import { utcDate } from '@/utils/reading'
import { useAuthStore } from '@/stores/auth'
import type { NewsDetail, Comment } from '@/types'
import CommentItem from '@/components/CommentItem.vue'

const route = useRoute()
const authStore = useAuthStore()

const loading = ref(true)
const news = ref<NewsDetail | null>(null)
const comments = ref<Comment[]>([])
const newComment = ref('')
const submitting = ref(false)
const replyingTo = ref<Comment | null>(null)

function handleReply(comment: Comment) {
  replyingTo.value = comment
  // Scroll to comment input area
  const inputEl = document.querySelector('.comment-input') as HTMLElement | null
  if (inputEl) {
    inputEl.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
}

function cancelReply() {
  replyingTo.value = null
  newComment.value = ''
}

// Translation state
const translating = ref(false)
const translatedLang = ref<string | null>(null)
const translatedTitle = ref('')
const translatedContent = ref('')
const showLangPopover = ref(false)

const languages = [
  { code: 'zh', name: '中文', flag: '🇨🇳' },
  { code: 'en', name: 'English', flag: '🇬🇧' },
  { code: 'ja', name: '日本語', flag: '🇯🇵' },
  { code: 'ko', name: '한국어', flag: '🇰🇷' },
  { code: 'fr', name: 'Français', flag: '🇫🇷' },
  { code: 'de', name: 'Deutsch', flag: '🇩🇪' },
  { code: 'es', name: 'Español', flag: '🇪🇸' },
]

const newsId = Number(route.params.id)

// Computed display values: show translated or original
const displayTitle = computed(() => {
  if (translatedLang.value && translatedTitle.value) return translatedTitle.value
  return news.value?.title || ''
})

const displayContent = computed(() => {
  const raw = translatedLang.value && translatedContent.value
    ? translatedContent.value
    : news.value?.content || ''
  // Sanitize HTML to prevent XSS — allow safe formatting tags only
  return DOMPurify.sanitize(raw, {
    ALLOWED_TAGS: ['p', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a', 'img',
      'ul', 'ol', 'li', 'blockquote', 'pre', 'code', 'em', 'strong', 'table',
      'thead', 'tbody', 'tr', 'th', 'td', 'figure', 'figcaption', 'hr'],
    ALLOWED_ATTR: ['href', 'src', 'alt', 'title', 'target', 'rel', 'class'],
    FORBID_ATTR: ['onerror', 'onload', 'onclick'],
    ADD_ATTR: ['rel'],
    FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'form', 'input', 'button', 'textarea', 'select'],
    ALLOW_DATA_ATTR: false,
    ALLOW_UNKNOWN_PROTOCOLS: false,
    SAFE_FOR_TEMPLATES: true,
    RETURN_DOM: false,
    RETURN_DOM_FRAGMENT: false,
    USE_PROFILES: { html: true },
    CUSTOM_ELEMENT_HANDLING: { tagNameCheck: null, attributeNameCheck: null, allowCustomizedBuiltInElements: false },
  })
})

function langLabel(code: string): string {
  const lang = languages.find(l => l.code === code)
  return lang ? `${lang.flag} ${lang.name}` : code
}

async function handleTranslate(targetLang: string) {
  showLangPopover.value = false
  translating.value = true
  try {
    const resp = await translateNews(newsId, targetLang)
    translatedTitle.value = resp.data.title
    translatedContent.value = resp.data.content
    translatedLang.value = targetLang
    ElMessage.success('翻译完成')
  } catch (error: any) {
    console.error('Translation failed:', error)
    ElMessage.error(error?.response?.data?.detail || '翻译失败，请稍后重试')
  } finally {
    translating.value = false
  }
}

function restoreOriginal() {
  translatedLang.value = null
  translatedTitle.value = ''
  translatedContent.value = ''
  showLangPopover.value = false
  ElMessage.info('已恢复原文')
}

const summaryParagraphs = computed(() => {
  if (!news.value?.summary) return []
  return news.value.summary
    .split(/\n{2,}|(?<=[.!?。！？])\s{2,}/)
    .map((p: string) => p.trim())
    .filter((p: string) => p.length > 0)
})

function formatDate(dateStr: string | null): string {
  const date = utcDate(dateStr)
  if (!date) return '未知'
  return date.toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  })
}

function openOriginalLink() {
  if (news.value?.original_url) {
    window.open(news.value.original_url, '_blank')
  }
}

async function fetchNewsDetail() {
  loading.value = true
  try {
    const response = await getNewsDetail(newsId)
    news.value = response.data
  } catch (error) {
    console.error('Failed to fetch news detail:', error)
  } finally {
    loading.value = false
  }
}

async function fetchComments() {
  try {
    const response = await getComments(newsId)
    comments.value = response.data
  } catch (error) {
    console.error('Failed to fetch comments:', error)
  }
}

async function handleSubmitComment() {
  if (!newComment.value.trim()) return
  submitting.value = true
  try {
    const data: { content: string; parent_id?: number } = { content: newComment.value.trim() }
    if (replyingTo.value) {
      data.parent_id = replyingTo.value.id
    }
    await createComment(newsId, data)
    const isReply = !!replyingTo.value
    newComment.value = ''
    replyingTo.value = null
    ElMessage.success(isReply ? '回复成功' : '评论发表成功')
    await fetchComments()
  } catch (error) {
    ElMessage.error(replyingTo.value ? '回复失败' : '发表评论失败')
    console.error('Failed to submit comment:', error)
  } finally {
    submitting.value = false
  }
}

async function handleDeleteComment(id: number) {
  try {
    await ElMessageBox.confirm('确定要删除这条评论吗？', '确认删除', {
      type: 'warning'
    })
    await deleteComment(id)
    ElMessage.success('评论已删除')
    comments.value = comments.value.filter(c => c.id !== id)
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除评论失败')
      console.error('Failed to delete comment:', error)
    }
  }
}

onMounted(() => {
  fetchNewsDetail()
  fetchComments()
  // Record view for recommendation system (fire-and-forget)
  if (authStore.isLoggedIn) {
    recordNewsView(newsId).catch(() => {})
  }
})
</script>

<style scoped>
.news-detail-view {
  max-width: 900px;
  margin: 0 auto;
}

.detail-card {
  margin-bottom: 20px;
}

.detail-title {
  font-size: 24px;
  font-weight: 700;
  color: #f1f5f9;
  margin: 0 0 16px 0;
  line-height: 1.4;
}

/* ---- Translation UI ---- */
.title-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 16px;
}

.title-row .detail-title {
  flex: 1;
  margin-bottom: 0;
}

.translate-btn {
  flex-shrink: 0;
  margin-top: 4px;
  border-radius: 8px !important;
  font-weight: 500;
  white-space: nowrap;
}

.translate-popover-content {
  padding: 4px 0;
}

.popover-title {
  font-size: 13px;
  font-weight: 600;
  color: #64748b;
  margin-bottom: 10px;
  padding: 0 2px;
}

.lang-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}

.lang-option {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  border: 1px solid rgba(148, 163, 184, 0.12);
  border-radius: 8px;
  background: rgba(15, 23, 42, 0.3);
  cursor: pointer;
  transition: all 0.2s;
  font-size: 13px;
  color: #f1f5f9;
}

.lang-option:hover {
  background: rgba(34, 197, 94, 0.1);
  border-color: rgba(34, 197, 94, 0.3);
}

.lang-option.active {
  background: rgba(34, 197, 94, 0.15);
  border-color: #22c55e;
  color: #4ade80;
  font-weight: 600;
}

.lang-option:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.lang-flag {
  font-size: 16px;
}

.lang-name {
  font-size: 12px;
}

.popover-footer {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(148, 163, 184, 0.08);
  text-align: center;
}

.detail-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.meta-text {
  font-size: 13px;
  color: #475569;
}

.detail-summary-fallback {
  margin-top: 16px;
}

.detail-summary-fallback p {
  font-size: 15px;
  color: #f1f5f9;
  line-height: 1.9;
  margin: 0 0 14px 0;
}

.detail-content {
  font-size: 16px;
  color: #f1f5f9;
  line-height: 1.9;
  word-wrap: break-word;
  overflow-wrap: break-word;
}

/* --- Headings --- */
.detail-content :deep(h1),
.detail-content :deep(h2),
.detail-content :deep(h3),
.detail-content :deep(h4),
.detail-content :deep(h5),
.detail-content :deep(h6) {
  font-weight: 700;
  color: #e2e8f0;
  line-height: 1.4;
  margin: 1.6em 0 0.8em;
}
.detail-content :deep(h1) { font-size: 1.6em; border-bottom: 2px solid rgba(148,163,184,0.08); padding-bottom: 0.3em; }
.detail-content :deep(h2) { font-size: 1.4em; border-bottom: 1px solid rgba(148,163,184,0.08); padding-bottom: 0.25em; }
.detail-content :deep(h3) { font-size: 1.2em; }
.detail-content :deep(h4) { font-size: 1.1em; }
.detail-content :deep(h5),
.detail-content :deep(h6) { font-size: 1em; color: #94a3b8; }

/* --- Paragraphs --- */
.detail-content :deep(p) {
  margin: 0.8em 0;
  line-height: 1.9;
}

/* --- Links --- */
.detail-content :deep(a) {
  color: #22c55e;
  text-decoration: none;
  border-bottom: 1px solid transparent;
  transition: border-color 0.2s;
}
.detail-content :deep(a:hover) {
  border-bottom-color: #22c55e;
}

/* --- Images --- */
.detail-content :deep(img) {
  max-width: 100%;
  height: auto;
  border-radius: 6px;
  margin: 1em 0;
  display: block;
}

/* --- Figures --- */
.detail-content :deep(figure) {
  margin: 1.2em 0;
  text-align: center;
}
.detail-content :deep(figcaption) {
  font-size: 0.85em;
  color: #475569;
  margin-top: 0.5em;
}

/* --- Blockquotes --- */
.detail-content :deep(blockquote) {
  margin: 1em 0;
  padding: 0.8em 1.2em;
  border-left: 4px solid #22c55e;
  background: rgba(15,23,42,0.6);
  color: #94a3b8;
  border-radius: 0 4px 4px 0;
}
.detail-content :deep(blockquote p) {
  margin: 0.4em 0;
}

/* --- Code --- */
.detail-content :deep(pre) {
  background: #0a0e1a;
  color: #cdd6f4;
  padding: 1em 1.2em;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 0.88em;
  line-height: 1.6;
  margin: 1em 0;
}
.detail-content :deep(pre code) {
  background: none;
  padding: 0;
  color: inherit;
  font-size: inherit;
  border-radius: 0;
}
.detail-content :deep(code) {
  background: rgba(15,23,42,0.8);
  padding: 0.15em 0.4em;
  border-radius: 4px;
  font-size: 0.9em;
  font-family: "JetBrains Mono", "Fira Code", "SF Mono", Menlo, Consolas, monospace;
  color: #4ade80;
}

/* --- Lists --- */
.detail-content :deep(ul),
.detail-content :deep(ol) {
  margin: 0.8em 0;
  padding-left: 1.8em;
}
.detail-content :deep(li) {
  margin: 0.3em 0;
  line-height: 1.8;
}
.detail-content :deep(ul li) { list-style-type: disc; }
.detail-content :deep(ol li) { list-style-type: decimal; }
.detail-content :deep(ul ul li) { list-style-type: circle; }

/* --- Tables --- */
.detail-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 1em 0;
  font-size: 0.92em;
  overflow-x: auto;
  display: block;
}
.detail-content :deep(th),
.detail-content :deep(td) {
  border: 1px solid rgba(148,163,184,0.12);
  padding: 0.6em 0.8em;
  text-align: left;
}
.detail-content :deep(th) {
  background: #151b30;
  font-weight: 600;
  color: #f1f5f9;
}
.detail-content :deep(tr:nth-child(even)) {
  background: rgba(15,23,42,0.3);
}

/* --- Horizontal Rule --- */
.detail-content :deep(hr) {
  border: none;
  border-top: 1px solid rgba(148,163,184,0.08);
  margin: 1.5em 0;
}

/* --- First child no top margin --- */
.detail-content :deep(> :first-child) {
  margin-top: 0;
}

.detail-actions {
  margin-top: 24px;
  text-align: right;
  border-top: 1px solid rgba(148,163,184,0.08);
  padding-top: 16px;
}

.source-link {
  margin-top: 12px;
  font-size: 13px;
  color: #475569;
  word-break: break-all;
  text-align: left;
}

.source-link a {
  color: #22c55e;
  text-decoration: none;
}

.source-link a:hover {
  text-decoration: underline;
}

.comments-section {
  margin-top: 20px;
}

.comments-header {
  font-size: 16px;
  font-weight: 600;
}

.comment-input {
  margin-bottom: 20px;
}

.reply-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  margin-bottom: 8px;
  background: rgba(34, 197, 94, 0.08);
  border: 1px solid rgba(34, 197, 94, 0.2);
  border-radius: 8px;
  font-size: 13px;
  color: #94a3b8;
}

.reply-hint strong {
  color: #22c55e;
}

.comments-list {
  margin-top: 16px;
}

/* Mobile responsive */
@media (max-width: 768px) {
  .title-row {
    gap: 8px;
  }
  .detail-title {
    font-size: 20px;
    margin-bottom: 0;
  }
  .translate-btn {
    font-size: 12px;
    padding: 4px 8px;
  }
  .detail-meta {
    gap: 8px;
  }
  .meta-text {
    font-size: 12px;
  }
  .detail-content {
    font-size: 15px;
    line-height: 1.8;
  }
  .detail-actions {
    text-align: left;
  }
  .detail-actions .el-button {
    width: 100%;
  }
  .source-link {
    font-size: 12px;
  }
  .comments-header {
    font-size: 15px;
  }
  .comment-input .el-textarea {
    font-size: 14px;
  }
  .comment-input .el-button {
    width: 100%;
  }
  .comments-section :deep(.el-card__body) {
    padding: 14px;
  }
  .detail-card :deep(.el-card__body) {
    padding: 16px 14px;
  }
}

@media (max-width: 480px) {
  .title-row {
    flex-wrap: wrap;
    gap: 6px;
  }
  .title-row .detail-title {
    flex-basis: 100%;
  }
  .translate-btn {
    width: 100%;
  }
  .detail-title {
    font-size: 18px;
    line-height: 1.3;
  }
  .detail-meta {
    gap: 6px;
  }
  .detail-content {
    font-size: 14px;
    line-height: 1.75;
  }
  .detail-card :deep(.el-card__body) {
    padding: 12px 10px;
  }
  .comments-section :deep(.el-card__body) {
    padding: 10px;
  }
  .comment-header {
    flex-wrap: wrap;
    gap: 6px;
  }
  .lang-grid {
    grid-template-columns: 1fr 1fr;
    gap: 4px;
  }
  .lang-option {
    padding: 6px 8px;
    font-size: 12px;
  }
}
</style>

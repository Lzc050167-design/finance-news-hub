<template>
  <el-card class="news-card" shadow="hover" @click="goToDetail">
    <div class="news-card-body">
      <div class="news-image">
        <img :src="displayImage" :alt="news.title" :class="{ 'fallback-logo': imgError || !news.image_url }" @error="handleImgError" />
      </div>
      <div class="news-content">
        <h3 class="news-title">{{ news.title }}</h3>
        <p class="news-summary">{{ truncatedSummary }}</p>
        <div class="news-meta">
          <el-tag size="small" type="info">{{ news.source_name }}</el-tag>
          <el-tag size="small" v-if="news.category_name">{{ news.category_name }}</el-tag>
          <span class="news-time">{{ formatDate(news.published_at) }}</span>
        </div>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { NewsItem } from '@/types'

const props = defineProps<{
  news: NewsItem
}>()

const router = useRouter()

// Brand colors for known sources
const brandColors: Record<string, string> = {
  '澎湃新闻': '#d32f2f',
  '华尔街见闻': '#1565c0',
  '东方财富': '#e65100',
  '掘金': '#2979ff',
  '知乎': '#0288d1',
  'GitHub': '#333333',
  '今日头条': '#d32f2f',
}
const defaultColor = '#78909c'

function makeLogo(name: string): string {
  const color = brandColors[name] || defaultColor
  // Estimate text width: Chinese ~1em, English/digits ~0.6em
  let estWidth = 0
  for (const ch of name) {
    estWidth += /[\u4e00-\u9fff\u3000-\u303f]/.test(ch) ? 1 : 0.6
  }
  const fontSize = Math.min(42, Math.max(14, Math.floor(160 / estWidth)))
  // Strict sanitization: only allow alphanumeric, spaces, and common CJK ranges
  const safeName = name.replace(/[^\w\s\u4e00-\u9fff\u3000-\u303f\uff00-\uffef&]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return 'data:image/svg+xml,' + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 120"><rect width="200" height="120" rx="14" fill="${color}"/><text x="100" y="68" text-anchor="middle" fill="#fff" font-size="${fontSize}" font-weight="700" font-family="Arial,Helvetica,sans-serif">${safeName}</text></svg>`
  )
}

const imgError = ref(false)

const displayImage = computed(() => {
  if (props.news.image_url && !imgError.value) return props.news.image_url
  const name = props.news.source_name?.trim()
  return name ? makeLogo(name) : makeLogo('News')
})

watch(() => props.news.image_url, () => {
  imgError.value = false
})

function handleImgError() {
  imgError.value = true
}

const truncatedSummary = computed(() => {
  if (!props.news.summary) return ''
  const text = props.news.summary
  return text.length > 150 ? text.slice(0, 150) + '...' : text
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

function goToDetail() {
  router.push(`/news/${props.news.id}`)
}
</script>

<style scoped>
.news-card {
  cursor: pointer;
  margin-bottom: 16px;
  transition: transform .25s cubic-bezier(.16,1,.3,1), box-shadow .25s cubic-bezier(.16,1,.3,1), border-color .25s cubic-bezier(.16,1,.3,1);
  background: rgba(15,23,42,0.45);
  border: 1px solid rgba(148,163,184,0.08);
  border-radius: 8px;
}

.news-card:hover {
  transform: translateY(-2px);
  border-color: rgba(34,197,94,0.3);
  box-shadow: 0 4px 24px rgba(34,197,94,0.12), 0 0 0 1px rgba(34,197,94,0.15);
}

.news-card-body {
  display: flex;
  gap: 16px;
}

.news-image {
  flex-shrink: 0;
  width: 180px;
  height: 120px;
  border-radius: 4px;
  overflow: hidden;
}

.news-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.news-image img.fallback-logo {
  object-fit: contain;
  padding: 10%;
  background: #151b30;
}

.news-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}

.news-title {
  margin: 0 0 8px 0;
  font-size: 16px;
  font-weight: 600;
  color: #f1f5f9;
  line-height: 1.4;
}

.news-summary {
  margin: 0 0 12px 0;
  font-size: 14px;
  color: #94a3b8;
  line-height: 1.6;
}

.news-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.news-time {
  font-size: 12px;
  color: #475569;
}

/* Mobile: stack vertically */
@media (max-width: 768px) {
  .news-card-body {
    flex-direction: column;
    gap: 10px;
  }
  .news-image {
    width: 100%;
    height: 150px;
  }
  .news-title {
    font-size: 15px;
    margin-bottom: 6px;
  }
  .news-summary {
    font-size: 13px;
    margin-bottom: 8px;
    line-height: 1.5;
  }
  .news-meta {
    gap: 6px;
  }
  .news-card {
    margin-bottom: 12px;
  }
  .news-card :deep(.el-card__body) {
    padding: 14px;
  }
}

/* Small mobile */
@media (max-width: 480px) {
  .news-image {
    height: 130px;
  }
  .news-title {
    font-size: 14px;
  }
  .news-summary {
    font-size: 12px;
  }
  .news-card :deep(.el-card__body) {
    padding: 10px;
  }
}

/* Tablet: smaller side image */
@media (min-width: 769px) and (max-width: 1024px) {
  .news-image {
    width: 150px;
    height: 100px;
  }
}
</style>

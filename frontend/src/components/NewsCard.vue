<template>
  <article class="editorial-card" :class="{ featured, compact, 'has-image': displayImage }">
    <router-link :to="'/news/' + news.id" class="editorial-card-link">
      <div class="article-copy">
        <div class="article-kicker"><span v-if="featured" class="lead-label">最新关注</span><span>{{ news.category_name || '财经资讯' }}</span><span class="article-arrow" aria-hidden="true">↗</span></div>
        <h3>{{ news.title }}</h3>
        <p v-if="truncatedSummary" class="article-summary">{{ truncatedSummary }}</p>
        <div class="article-meta"><span class="article-source">{{ news.source_name }}</span><span aria-hidden="true">/</span><time :datetime="news.published_at || undefined">{{ formatDate(news.published_at) }}</time></div>
      </div>
      <div v-if="displayImage && !compact" class="article-image"><img :src="displayImage" alt="" loading="lazy" @error="handleImgError"></div>
      <div v-else-if="featured" class="article-placeholder" aria-hidden="true"><span>FNH</span><small>THE BRIEFING</small><i></i></div>
    </router-link>
  </article>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { utcDate } from '@/utils/reading'
import type { NewsItem } from '@/types'
const props = withDefaults(defineProps<{ news: NewsItem; featured?: boolean; compact?: boolean }>(), { featured: false, compact: false })
const imgError = ref(false)
const displayImage = computed(() => props.news.image_url && !imgError.value ? props.news.image_url : null)
watch(() => props.news.image_url, () => { imgError.value = false })
function handleImgError() { imgError.value = true }
const truncatedSummary = computed(() => {
  if (!props.news.summary) return ''
  const text = props.news.summary.replace(/<[^>]+>/g, '')
  return text.length > 140 ? text.slice(0, 140) + '…' : text
})
function formatDate(value: string | null) {
  if (!value) return '发布时间未提供'
  const date = utcDate(value)
  if (!date) return '发布时间未提供'
  const diff = Date.now() - date.getTime()
  if (diff >= 0 && diff < 3600000) return '刚刚'
  if (diff >= 0 && diff < 86400000) return Math.floor(diff / 3600000) + ' 小时前'
  if (diff >= 0 && diff < 604800000) return Math.floor(diff / 86400000) + ' 天前'
  return date.toLocaleDateString('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
}
</script>


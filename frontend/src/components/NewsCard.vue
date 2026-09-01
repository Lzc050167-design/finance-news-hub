<template>
  <article class="card-hover group rounded-2xl bg-stone-900 border border-stone-800 overflow-hidden cursor-pointer" @click="goToDetail">
    <div class="aspect-video bg-gradient-to-br from-stone-800 to-stone-900 relative overflow-hidden">
      <!-- Image or fallback icon -->
      <div v-if="news.image_url && !imgError" class="absolute inset-0">
        <img :src="news.image_url" :alt="news.title" class="w-full h-full object-cover" @error="handleImgError" />
      </div>
      <div v-else class="absolute inset-0 flex items-center justify-center">
        <svg class="w-12 h-12 text-stone-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z"/>
        </svg>
      </div>
      <!-- Category badge -->
      <div v-if="news.category_name" class="absolute top-3 left-3">
        <span class="px-2.5 py-1 rounded-full text-xs font-medium" :class="categoryBadgeClass">
          {{ news.category_name }}
        </span>
      </div>
    </div>
    <div class="p-5">
      <div class="flex items-center gap-2 text-xs text-stone-500 mb-3">
        <span class="font-medium text-primary-400">{{ news.source_name }}</span>
        <span>&middot;</span>
        <time>{{ formatTime(news.published_at) }}</time>
      </div>
      <h3 class="text-lg font-semibold text-white group-hover:text-primary-400 transition-colors line-clamp-2 mb-2">
        {{ news.title }}
      </h3>
      <p v-if="truncatedSummary" class="text-sm text-stone-400 line-clamp-2">
        {{ truncatedSummary }}
      </p>
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { NewsItem } from '@/types'

const props = defineProps<{
  news: NewsItem
}>()

const router = useRouter()
const imgError = ref(false)

watch(() => props.news.image_url, () => {
  imgError.value = false
})

function handleImgError() {
  imgError.value = true
}

const truncatedSummary = computed(() => {
  if (!props.news.summary) return ''
  return props.news.summary.length > 120 ? props.news.summary.slice(0, 120) + '...' : props.news.summary
})

// Category color mapping
const categoryColors: Record<string, string> = {
  '月度亮点': 'bg-amber-500/20 text-amber-300 border border-amber-500/30',
  'LLM 产品': 'bg-orange-500/20 text-orange-400 border border-orange-500/30',
  '算力基础': 'bg-yellow-600/20 text-yellow-400 border border-yellow-600/30',
  'AI Agent': 'bg-primary-500/20 text-primary-300 border border-primary-500/30',
  '具身智能': 'bg-rose-500/20 text-rose-400 border border-rose-500/30',
  '政策监管': 'bg-red-500/20 text-red-400 border border-red-500/30',
  '并购融资': 'bg-amber-600/20 text-amber-400 border border-amber-600/30',
  '开源项目': 'bg-lime-600/20 text-lime-400 border border-lime-600/30',
}

const categoryBadgeClass = computed(() => {
  return categoryColors[props.news.category_name || ''] || 'bg-stone-500/20 text-stone-400 border border-stone-500/30'
})

function formatTime(dateStr: string | null): string {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  const now = new Date()
  const diff = now.getTime() - d.getTime()
  const hours = Math.floor(diff / 3600000)
  if (hours < 1) return '刚刚'
  if (hours < 24) return hours + ' 小时前'
  const days = Math.floor(hours / 24)
  if (days < 7) return days + ' 天前'
  return d.toLocaleDateString('zh-CN')
}

function goToDetail() {
  router.push(`/news/${props.news.id}`)
}
</script>

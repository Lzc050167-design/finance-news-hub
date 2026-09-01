<template>
  <div>
    <!-- New news banner -->
    <Transition name="banner-slide">
      <div v-if="newNewsBanner" class="fixed top-0 left-0 right-0 z-[2000] flex items-center justify-center gap-3 px-5 py-2.5 bg-gradient-to-r from-primary-500/95 to-amber-500/95 text-white text-sm backdrop-blur-xl shadow-lg">
        <span class="w-2 h-2 rounded-full bg-white animate-pulse"></span>
        <span class="font-medium">{{ newNewsSource }} 刚更新了 {{ newNewsCount }} 条新闻</span>
        <button class="px-3.5 py-1 rounded-full border border-white/50 bg-white/15 text-white text-xs cursor-pointer hover:bg-white/30 transition-colors" @click="refreshForNew">立即查看</button>
        <button class="bg-none border-none text-white/70 text-lg cursor-pointer hover:text-white px-1" @click="dismissBanner">&times;</button>
      </div>
    </Transition>

    <!-- Hero Section -->
    <section class="relative overflow-hidden py-20 sm:py-28 lg:py-32">
      <!-- Background decoration -->
      <div class="absolute inset-0 -z-10">
        <div class="absolute top-1/4 left-1/4 w-96 h-96 bg-primary-500/10 rounded-full blur-3xl"></div>
        <div class="absolute bottom-1/4 right-1/4 w-96 h-96 bg-amber-500/10 rounded-full blur-3xl"></div>
      </div>

      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="max-w-3xl mx-auto text-center">
          <!-- Badge -->
          <div class="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-primary-500/10 border border-primary-500/20 text-primary-400 text-sm font-medium mb-6 animate-fade-in-up">
            <span class="relative flex h-2 w-2">
              <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary-400 opacity-75"></span>
              <span class="relative inline-flex rounded-full h-2 w-2 bg-primary-500"></span>
            </span>
            实时聚合 {{ sources.length }}+ 财经数据源
          </div>

          <!-- Heading -->
          <h1 class="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight mb-6 animate-fade-in-up" style="animation-delay: 0.1s">
            <span class="text-white">你的</span>
            <span class="gradient-text">智能财经</span>
            <br class="hidden sm:block">
            <span class="text-white">信息枢纽</span>
          </h1>

          <!-- Subtitle -->
          <p class="text-lg sm:text-xl text-stone-400 mb-10 animate-fade-in-up" style="animation-delay: 0.2s">
            AI 驱动的财经新闻聚合平台，每日自动抓取多源资讯，<br class="hidden sm:block">生成中文标题与摘要，根据你的偏好智能推荐。
          </p>

          <!-- CTA Buttons -->
          <div class="flex flex-col sm:flex-row items-center justify-center gap-4 animate-fade-in-up" style="animation-delay: 0.3s">
            <button @click="scrollToNews" class="w-full sm:w-auto px-8 py-3.5 rounded-full bg-primary-600 hover:bg-primary-500 text-white font-medium transition-all hover:shadow-lg hover:shadow-primary-500/25">
              开始阅读
            </button>
            <button @click="scrollToSources" class="w-full sm:w-auto px-8 py-3.5 rounded-full bg-stone-800 hover:bg-stone-700 text-white font-medium transition-colors border border-stone-700">
              浏览数据源
            </button>
          </div>
        </div>

        <!-- Stats -->
        <div class="mt-16 grid grid-cols-2 sm:grid-cols-4 gap-6 max-w-2xl mx-auto animate-fade-in-up" style="animation-delay: 0.4s">
          <div class="text-center">
            <div class="text-3xl font-bold text-white">{{ total.toLocaleString() }}+</div>
            <div class="text-sm text-stone-500 mt-1">每日新闻</div>
          </div>
          <div class="text-center">
            <div class="text-3xl font-bold text-white">{{ sources.length }}</div>
            <div class="text-sm text-stone-500 mt-1">数据源</div>
          </div>
          <div class="text-center">
            <div class="text-3xl font-bold text-white">AI</div>
            <div class="text-sm text-stone-500 mt-1">智能推荐</div>
          </div>
          <div class="text-center">
            <div class="text-3xl font-bold text-white">24/7</div>
            <div class="text-sm text-stone-500 mt-1">自动更新</div>
          </div>
        </div>
      </div>
    </section>

    <!-- Recommendation section for logged-in users -->
    <section v-if="authStore.isLoggedIn && recommendedNews.length > 0" class="py-12 sm:py-16" ref="recommendedRef">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="flex items-end justify-between mb-8">
          <div>
            <h2 class="text-2xl sm:text-3xl font-bold text-white">为你推荐</h2>
            <p class="text-stone-400 mt-2">根据你的兴趣精选</p>
          </div>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 stagger-children">
          <NewsCard v-for="item in recommendedNews.slice(0, 6)" :key="'rec-' + item.id" :news="item" />
        </div>
      </div>
    </section>

    <!-- News Section -->
    <section id="news" class="py-16 sm:py-20" ref="newsRef">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <!-- Section header -->
        <div class="flex items-end justify-between mb-10">
          <div>
            <h2 class="text-2xl sm:text-3xl font-bold text-white">{{ searchQuery ? '搜索结果' : '最新资讯' }}</h2>
            <p class="text-stone-400 mt-2">每日精选财经要闻</p>
          </div>
        </div>

        <!-- Category pills -->
        <div class="flex flex-wrap gap-2 mb-6">
          <button
            class="category-pill"
            :class="{ active: !selectedCategory }"
            @click="selectCategory('')"
          >全部</button>
          <button
            v-for="cat in categories"
            :key="cat.slug"
            class="category-pill"
            :class="{ active: selectedCategory === cat.slug }"
            @click="selectCategory(cat.slug)"
          >{{ cat.name }}</button>
        </div>

        <!-- Search + Source filter -->
        <div class="flex flex-col sm:flex-row gap-3 mb-8">
          <div class="flex-1">
            <div class="relative">
              <svg class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-stone-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
              </svg>
              <input
                v-model="searchQuery"
                type="text"
                placeholder="搜索财经新闻..."
                class="w-full pl-10 pr-4 py-2.5 rounded-full bg-stone-800 border border-stone-700 text-white text-sm placeholder-stone-500 focus:outline-none focus:border-primary-500 focus:ring-1 focus:ring-primary-500 transition-colors"
                @keyup.enter="handleSearch"
              />
            </div>
          </div>
          <select
            v-model="selectedSource"
            class="px-4 py-2.5 rounded-full bg-stone-800 border border-stone-700 text-white text-sm focus:outline-none focus:border-primary-500 transition-colors appearance-none cursor-pointer"
            @change="handleSearch"
          >
            <option value="">全部来源</option>
            <option v-for="src in sources" :key="src.id" :value="src.id">{{ src.name }}</option>
          </select>
        </div>

        <!-- News grid -->
        <div v-loading="loading" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 stagger-children">
          <template v-if="newsList.length > 0">
            <NewsCard v-for="item in newsList" :key="item.id" :news="item" />
          </template>
        </div>

        <!-- Empty state -->
        <div v-if="!loading && newsList.length === 0" class="text-center py-16">
          <svg class="w-16 h-16 text-stone-700 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z"/>
          </svg>
          <p class="text-stone-500">暂无新闻数据</p>
        </div>

        <!-- Load more / Pagination -->
        <div v-if="total > 0" class="mt-10 flex flex-col items-center gap-4">
          <div class="flex items-center gap-2">
            <button
              v-if="currentPage > 1"
              @click="changePage(currentPage - 1)"
              class="px-4 py-2 rounded-full bg-stone-800 hover:bg-stone-700 text-white text-sm font-medium transition-colors border border-stone-700"
            >上一页</button>
            <span class="text-sm text-stone-500 px-4">{{ currentPage }} / {{ Math.ceil(total / pageSize) }}</span>
            <button
              v-if="currentPage * pageSize < total"
              @click="changePage(currentPage + 1)"
              class="px-4 py-2 rounded-full bg-stone-800 hover:bg-stone-700 text-white text-sm font-medium transition-colors border border-stone-700"
            >下一页</button>
          </div>
        </div>
      </div>
    </section>

    <!-- Sources Section -->
    <section id="sources" class="py-16 sm:py-20 bg-stone-900/50" ref="sourcesRef">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="text-center mb-12">
          <h2 class="text-2xl sm:text-3xl font-bold text-white">数据源</h2>
          <p class="text-stone-400 mt-2">覆盖全球主流财经媒体与监管机构</p>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4">
          <button
            v-for="(src, i) in sources"
            :key="src.id"
            class="card-hover group flex flex-col items-center p-4 rounded-xl bg-stone-800/50 border border-stone-700/50 hover:border-primary-500/50 transition-all"
            @click="filterBySource(src.id)"
          >
            <div class="w-12 h-12 rounded-full flex items-center justify-center text-white font-bold text-lg mb-3" :style="{ background: getSourceGradient(src.name) }">
              {{ getSourceIcon(src.name) }}
            </div>
            <span class="text-sm font-medium text-stone-300 group-hover:text-white transition-colors">{{ src.name }}</span>
          </button>
        </div>
      </div>
    </section>

    <!-- CTA Section -->
    <section v-if="!authStore.isLoggedIn" class="py-16 sm:py-20">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div class="relative rounded-3xl bg-gradient-to-br from-primary-600 to-primary-800 p-8 sm:p-12 lg:p-16 overflow-hidden">
          <div class="absolute inset-0 -z-10">
            <div class="absolute top-0 right-0 w-96 h-96 bg-white/10 rounded-full blur-3xl"></div>
            <div class="absolute bottom-0 left-0 w-96 h-96 bg-primary-400/20 rounded-full blur-3xl"></div>
          </div>
          <div class="relative max-w-2xl">
            <h2 class="text-2xl sm:text-3xl lg:text-4xl font-bold text-white mb-4">
              开启你的智能财经阅读之旅
            </h2>
            <p class="text-lg text-primary-100 mb-8">
              注册即可体验 AI 个性化推荐，根据你的阅读偏好，每日精选最相关的财经资讯。
            </p>
            <div class="flex flex-col sm:flex-row gap-4">
              <router-link to="/register" class="inline-flex items-center justify-center px-8 py-3.5 rounded-full bg-white text-primary-700 font-semibold hover:bg-primary-50 transition-colors">
                免费注册
              </router-link>
              <router-link to="/login" class="inline-flex items-center justify-center px-8 py-3.5 rounded-full bg-primary-500/30 text-white font-semibold hover:bg-primary-500/40 transition-colors border border-white/20">
                已有账号？登录
              </router-link>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { getNewsList, getCategories, getSources, getRecommendedNews } from '@/api/news'
import { useAuthStore } from '@/stores/auth'
import type { NewsItem, Category, Source } from '@/types'
import NewsCard from '@/components/NewsCard.vue'

const authStore = useAuthStore()
const recommendedNews = ref<NewsItem[]>([])
const recommendedRef = ref<HTMLElement>()
const newsRef = ref<HTMLElement>()
const sourcesRef = ref<HTMLElement>()

const searchQuery = ref('')
const selectedCategory = ref('')
const selectedSource = ref<number | ''>('')
const currentPage = ref(1)
const pageSize = 12
const total = ref(0)
const loading = ref(false)
const newsList = ref<NewsItem[]>([])
const categories = ref<Category[]>([])
const sources = ref<Source[]>([])

// Source gradient mapping — warm earthy tones
const sourceGradients: Record<string, string> = {
  '澎湃新闻': 'linear-gradient(135deg, #c2410c 0%, #ea580c 100%)',
  '华尔街见闻': 'linear-gradient(135deg, #9a3412 0%, #d4612e 100%)',
  '东方财富': 'linear-gradient(135deg, #d4612e 0%, #f59e0b 100%)',
  '财联社': 'linear-gradient(135deg, #c2410c 0%, #ea580c 100%)',
  '36': 'linear-gradient(135deg, #ea580c 0%, #fbbf24 100%)',
  '虎嗅': 'linear-gradient(135deg, #9a3412 0%, #d4612e 100%)',
  '界面新闻': 'linear-gradient(135deg, #d4612e 0%, #f59e0b 100%)',
  '第一财经': 'linear-gradient(135deg, #ea580c 0%, #fbbf24 100%)',
  '证券时报': 'linear-gradient(135deg, #c2410c 0%, #ea580c 100%)',
  '新浪财经': 'linear-gradient(135deg, #c2410c 0%, #ea580c 100%)',
  '雪球': 'linear-gradient(135deg, #f59e0b 0%, #fbbf24 100%)',
  '同花顺': 'linear-gradient(135deg, #ea580c 0%, #fbbf24 100%)',
  'SEC EDGAR': 'linear-gradient(135deg, #7c2d12 0%, #c2410c 100%)',
  'GitHub': 'linear-gradient(135deg, #9a3412 0%, #d4612e 100%)',
  'Bloomberg': 'linear-gradient(135deg, #9a3412 0%, #d4612e 100%)',
  'Reuters': 'linear-gradient(135deg, #ea580c 0%, #fbbf24 100%)',
}
const defaultGradients = [
  'linear-gradient(135deg, #9a3412 0%, #d4612e 100%)',
  'linear-gradient(135deg, #c2410c 0%, #ea580c 100%)',
  'linear-gradient(135deg, #d4612e 0%, #f59e0b 100%)',
  'linear-gradient(135deg, #ea580c 0%, #fbbf24 100%)',
  'linear-gradient(135deg, #f59e0b 0%, #fbbf24 100%)',
  'linear-gradient(135deg, #7c2d12 0%, #c2410c 100%)',
]

const sourceIcons: Record<string, string> = {
  '澎湃新闻': '澎', '华尔街见闻': '华', '东方财富': '东',
  '财联社': '财', '36氪': '36', '虎嗅': '虎',
  '界面新闻': '界', '第一财经': '一', '证券时报': '证',
  '新浪财经': '新', '雪球': '雪', '同花顺': '同',
  'SEC EDGAR': 'SEC', 'GitHub': 'GH', 'Bloomberg': 'BB',
  'Reuters': 'R',
}

function getSourceGradient(name: string): string {
  if (sourceGradients[name]) return sourceGradients[name]
  // Hash-based fallback
  let hash = 0
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) % defaultGradients.length
  return defaultGradients[Math.abs(hash)]
}

function getSourceIcon(name: string): string {
  return sourceIcons[name] || name.charAt(0)
}

function selectCategory(slug: string) {
  selectedCategory.value = slug
  currentPage.value = 1
  fetchNews()
}

function scrollToRecommended() {
  recommendedRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function scrollToNews() {
  newsRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function scrollToSources() {
  sourcesRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function filterBySource(sourceId: number) {
  selectedSource.value = sourceId
  selectedCategory.value = ''
  searchQuery.value = ''
  currentPage.value = 1
  fetchNews()
  scrollToNews()
}

async function fetchNews() {
  loading.value = true
  try {
    const params: Record<string, any> = {
      page: currentPage.value,
      page_size: pageSize
    }
    if (searchQuery.value) params.keyword = searchQuery.value
    if (selectedCategory.value) params.category = selectedCategory.value
    if (selectedSource.value) params.source_id = selectedSource.value

    const response = await getNewsList(params)
    newsList.value = response.data.items
    total.value = response.data.total
  } catch (error) {
    console.error('Failed to fetch news:', error)
  } finally {
    loading.value = false
  }
}

async function fetchCategories() {
  try {
    const response = await getCategories()
    categories.value = response.data
  } catch (error) {
    console.error('Failed to fetch categories:', error)
  }
}

async function fetchSources() {
  try {
    const response = await getSources()
    sources.value = response.data
  } catch (error) {
    console.error('Failed to fetch sources:', error)
  }
}

async function fetchRecommendations() {
  if (!authStore.isLoggedIn) return
  try {
    const response = await getRecommendedNews(6)
    recommendedNews.value = response.data
  } catch (error) {
    console.error('Failed to fetch recommendations:', error)
  }
}

function handleSearch() {
  currentPage.value = 1
  fetchNews()
}

function changePage(page: number) {
  currentPage.value = page
  fetchNews()
  scrollToNews()
}

// --- WebSocket real-time news push ---
const ws = ref<WebSocket | null>(null)
const newNewsBanner = ref(false)
const newNewsCount = ref(0)
const newNewsSource = ref('')
let wsReconnectTimer: ReturnType<typeof setTimeout> | null = null

function connectWS() {
  if (!authStore.isLoggedIn || !authStore.token) return

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${protocol}//${window.location.host}/ws/news`
  const socket = new WebSocket(url)
  ws.value = socket

  socket.onopen = () => {
    socket.send(JSON.stringify({ type: 'auth', token: authStore.token }))
  }

  socket.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data)
      if (msg.type === 'new_news' && msg.data) {
        newNewsCount.value += msg.data.new_count || 1
        newNewsSource.value = msg.data.source_name || ''
        newNewsBanner.value = true
      }
    } catch { /* ignore malformed */ }
  }

  socket.onclose = (event) => {
    ws.value = null
    if (event.code === 4001) return
    wsReconnectTimer = setTimeout(connectWS, 5000)
  }

  socket.onerror = () => {
    socket.close()
  }

  const pingInterval = setInterval(() => {
    if (socket.readyState === WebSocket.OPEN) {
      socket.send('ping')
    } else {
      clearInterval(pingInterval)
    }
  }, 30000)
}

function dismissBanner() {
  newNewsBanner.value = false
  newNewsCount.value = 0
  newNewsSource.value = ''
}

function refreshForNew() {
  dismissBanner()
  currentPage.value = 1
  fetchNews()
  if (authStore.isLoggedIn) fetchRecommendations()
}

onMounted(() => {
  fetchRecommendations()
  fetchNews()
  fetchCategories()
  fetchSources()
  connectWS()
})

onUnmounted(() => {
  if (ws.value) {
    ws.value.onclose = null
    ws.value.close()
  }
  if (wsReconnectTimer) clearTimeout(wsReconnectTimer)
})
</script>

<style scoped>
.banner-slide-enter-active,
.banner-slide-leave-active {
  transition: transform 0.35s ease, opacity 0.35s ease;
}
.banner-slide-enter-from,
.banner-slide-leave-to {
  transform: translateY(-100%);
  opacity: 0;
}
</style>

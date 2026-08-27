<template>
  <div class="home-view">
    <!-- New news banner -->
    <Transition name="banner-slide">
      <div v-if="newNewsBanner" class="new-news-banner">
        <span class="banner-pulse"></span>
        <span class="banner-text">
          {{ newNewsSource }} 刚更新了 {{ newNewsCount }} 条新闻
        </span>
        <button class="banner-btn" @click="refreshForNew">立即查看</button>
        <button class="banner-close" @click="dismissBanner">&times;</button>
      </div>
    </Transition>

    <!-- Ambient background orbs -->
    <div class="ambient-bg">
      <div class="orb orb-1"></div>
      <div class="orb orb-2"></div>
      <div class="orb orb-3"></div>
    </div>

    <!-- Hero -->
    <section class="hero fade-up">
      <div class="hero-badge">
        <span class="pulse-dot"></span>
        实时聚合 {{ sources.length }}+ 财经信息源
      </div>
      <h1>你的智能财经信息中枢</h1>
      <p>基于 AI 推荐算法，从全球优质财经媒体中筛选与你最相关的内容。让每一条新闻都值得关注。</p>

      <!-- Quick Actions -->
      <div class="quick-actions">
        <div class="action-card" @click="scrollToRecommended">
          <div class="action-icon green">
            <svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z"/></svg>
          </div>
          <div>
            <div class="action-label">为你推荐</div>
            <div class="action-sublabel">AI 个性化推荐</div>
          </div>
        </div>
        <div class="action-card" @click="handleSortHot">
          <div class="action-icon gold">
            <svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="M12 2C12 2 8 6 8 11C8 13 9.5 14.5 11 14.5C12.5 14.5 13 13.5 13 12.5C13 11 11 10 11 10C11 10 14 11 14 14C14 17 12 19 12 19"/><path d="M17 8C17 8 15 10 15 12.5C15 14 16 15 17 15C18 15 19 14 19 13C19 11.5 17 10.5 17 10.5C17 10.5 18.5 11 18.5 13"/></svg>
          </div>
          <div>
            <div class="action-label">热门资讯</div>
            <div class="action-sublabel">今日焦点新闻</div>
          </div>
        </div>
        <div class="action-card" @click="scrollToNews">
          <div class="action-icon blue">
            <svg width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="M21 21L16.65 16.65"/></svg>
          </div>
          <div>
            <div class="action-label">浏览全部</div>
            <div class="action-sublabel">探索所有新闻</div>
          </div>
        </div>
      </div>
    </section>

    <!-- Stats -->
    <div class="stats-bar fade-up" style="animation-delay:0.25s">
      <div class="stat-item">
        <div class="stat-value"><span class="accent">{{ total.toLocaleString() }}</span>+</div>
        <div class="stat-label">每日新闻</div>
      </div>
      <div class="stat-item">
        <div class="stat-value">{{ sources.length }}</div>
        <div class="stat-label">信息源</div>
      </div>
      <div class="stat-item">
        <div class="stat-value">AI</div>
        <div class="stat-label">智能推荐</div>
      </div>
      <div class="stat-item">
        <div class="stat-value">24/7</div>
        <div class="stat-label">实时更新</div>
      </div>
    </div>

    <!-- Recommendation section for logged-in users -->
    <div v-if="authStore.isLoggedIn && recommendedNews.length > 0" class="section-block fade-up" style="animation-delay:0.3s" ref="recommendedRef">
      <div class="section-header">
        <h2><span class="section-bar"></span> 为你推荐</h2>
        <el-tag type="warning" size="small" effect="plain">根据你的兴趣</el-tag>
      </div>
      <div class="featured-grid">
        <div v-for="item in recommendedNews.slice(0, 6)" :key="'rec-' + item.id" class="featured-card" @click="$router.push('/news/' + item.id)">
          <span class="news-tag rec-tag">推荐</span>
          <div class="news-title">{{ item.title }}</div>
          <div class="news-meta">
            <span>{{ item.source_name }}</span>
            <span class="dot"></span>
            <span>{{ formatTime(item.published_at) }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- News Sources -->
    <div class="section-block fade-up" style="animation-delay:0.35s">
      <div class="section-header">
        <h2><span class="section-bar"></span> 新闻来源</h2>
      </div>
      <div class="source-grid">
        <div
          v-for="(src, i) in sources"
          :key="src.id"
          class="source-card"
          :style="{ '--card-glow': getSourceGlow(src.name), animationDelay: (0.04 * i) + 's' }"
          @click="filterBySource(src.id)"
        >
          <div class="source-logo" :style="{ background: getSourceColor(src.name), boxShadow: '0 4px 14px ' + getSourceGlow(src.name) }">
            {{ getSourceIcon(src.name) }}
          </div>
          <div class="source-name">{{ src.name }}</div>
        </div>
      </div>
    </div>

    <!-- Featured / Latest News -->
    <div class="section-block fade-up" style="animation-delay:0.4s" ref="newsRef">
      <div class="section-header">
        <h2><span class="section-bar"></span> {{ searchQuery ? '搜索结果' : '精选快讯' }}</h2>
      </div>

      <!-- Search -->
      <div class="search-bar">
        <el-input
          v-model="searchQuery"
          placeholder="搜索财经新闻..."
          size="large"
          clearable
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
          <template #append>
            <el-button @click="handleSearch">搜索</el-button>
          </template>
        </el-input>
      </div>

      <!-- Filters -->
      <div class="filter-bar">
        <el-select
          v-model="selectedCategory"
          placeholder="全部分类"
          clearable
          @change="handleSearch"
        >
          <el-option
            v-for="cat in categories"
            :key="cat.slug"
            :label="cat.name"
            :value="cat.slug"
          />
        </el-select>
        <el-select
          v-model="selectedSource"
          placeholder="全部来源"
          clearable
          @change="handleSearch"
        >
          <el-option
            v-for="src in sources"
            :key="src.id"
            :label="src.name"
            :value="src.id"
          />
        </el-select>
      </div>

      <!-- News List -->
      <div v-loading="loading" class="news-list">
        <template v-if="newsList.length > 0">
          <NewsCard v-for="item in newsList" :key="item.id" :news="item" />
        </template>
        <el-empty v-else-if="!loading" description="暂无新闻数据" />
      </div>

      <div v-if="total > 0" class="pagination-wrapper">
        <el-pagination
          v-model:current-page="currentPage"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next, total"
          @current-change="fetchNews"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { getNewsList, getCategories, getSources, getRecommendedNews } from '@/api/news'
import { useAuthStore } from '@/stores/auth'
import type { NewsItem, Category, Source } from '@/types'
import NewsCard from '@/components/NewsCard.vue'

const authStore = useAuthStore()
const recommendedNews = ref<NewsItem[]>([])
const recommendedRef = ref<HTMLElement>()
const newsRef = ref<HTMLElement>()

const searchQuery = ref('')
const selectedCategory = ref('')
const selectedSource = ref<number | ''>('')
const currentPage = ref(1)
const pageSize = 10
const total = ref(0)
const loading = ref(false)
const newsList = ref<NewsItem[]>([])
const categories = ref<Category[]>([])
const sources = ref<Source[]>([])

// Source color mapping
const sourceColors: Record<string, string> = {
  '澎湃新闻': '#d32f2f', '华尔街见闻': '#1565c0', '东方财富': '#e65100',
  '财联社': '#c62828', '36氪': '#1a1a2e', '虎嗅': '#ff6d00',
  '界面新闻': '#00838f', '第一财经': '#283593', '证券时报': '#b71c1c',
  '新浪财经': '#d32f2f', '雪球': '#1b5e20', '同花顺': '#e91e63',
  'SEC EDGAR': '#37474f', 'GitHub': '#333', 'Bloomberg': '#311b92',
  'Reuters': '#ff6f00',
}
const sourceIcons: Record<string, string> = {
  '澎湃新闻': '澎', '华尔街见闻': '华', '东方财富': '东',
  '财联社': '财', '36氪': '36', '虎嗅': '虎',
  '界面新闻': '界', '第一财经': '一', '证券时报': '证',
  '新浪财经': '新', '雪球': '雪', '同花顺': '同',
  'SEC EDGAR': 'SEC', 'GitHub': 'GH', 'Bloomberg': 'BB',
  'Reuters': 'R',
}

function getSourceColor(name: string) { return sourceColors[name] || '#475569' }
function getSourceIcon(name: string) { return sourceIcons[name] || name.charAt(0) }
function getSourceGlow(name: string) {
  const c = getSourceColor(name)
  return c === '#333' || c === '#1a1a2e' ? 'rgba(255,255,255,0.06)' : c + '1f'
}

function formatTime(dateStr: string | null) {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  const now = new Date()
  const diff = now.getTime() - d.getTime()
  const hours = Math.floor(diff / 3600000)
  if (hours < 1) return '刚刚'
  if (hours < 24) return hours + '小时前'
  const days = Math.floor(hours / 24)
  if (days < 7) return days + '天前'
  return d.toLocaleDateString('zh-CN')
}

function scrollToRecommended() {
  recommendedRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function scrollToNews() {
  newsRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function handleSortHot() {
  selectedCategory.value = ''
  selectedSource.value = ''
  searchQuery.value = ''
  currentPage.value = 1
  fetchNews()
  scrollToNews()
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

// --- WebSocket real-time news push ---
const ws = ref<WebSocket | null>(null)
const newNewsBanner = ref(false)
const newNewsCount = ref(0)
const newNewsSource = ref('')
let wsReconnectTimer: ReturnType<typeof setTimeout> | null = null

function connectWS() {
  // Only connect WebSocket for authenticated users
  if (!authStore.isLoggedIn || !authStore.token) return

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${protocol}//${window.location.host}/ws/news`
  const socket = new WebSocket(url)
  ws.value = socket

  socket.onopen = () => {
    // Send token after connection established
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
    // Don't reconnect on auth rejection (4001) or intentional close
    if (event.code === 4001) return
    // Auto-reconnect after 5s
    wsReconnectTimer = setTimeout(connectWS, 5000)
  }

  socket.onerror = () => {
    socket.close()
  }

  // Keep-alive ping every 30s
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
    ws.value.onclose = null // prevent reconnect
    ws.value.close()
  }
  if (wsReconnectTimer) clearTimeout(wsReconnectTimer)
})
</script>

<style scoped>
/* New news banner */
.new-news-banner {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 10px 20px;
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.95), rgba(59, 130, 246, 0.95));
  color: #fff;
  font-size: 14px;
  backdrop-filter: blur(10px);
  box-shadow: 0 2px 20px rgba(0,0,0,0.3);
}
.banner-pulse {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #fff;
  animation: pulse-dot 1.5s ease-in-out infinite;
}
.banner-text {
  font-weight: 500;
}
.banner-btn {
  padding: 4px 14px;
  border-radius: 20px;
  border: 1px solid rgba(255,255,255,0.5);
  background: rgba(255,255,255,0.15);
  color: #fff;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}
.banner-btn:hover {
  background: rgba(255,255,255,0.3);
}
.banner-close {
  background: none;
  border: none;
  color: rgba(255,255,255,0.7);
  font-size: 18px;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}
.banner-close:hover {
  color: #fff;
}
.banner-slide-enter-active,
.banner-slide-leave-active {
  transition: transform 0.35s ease, opacity 0.35s ease;
}
.banner-slide-enter-from,
.banner-slide-leave-to {
  transform: translateY(-100%);
  opacity: 0;
}

.home-view {
  position: relative;
  max-width: 1200px;
  margin: 0 auto;
}

/* ===== Ambient Background ===== */
.ambient-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  overflow: hidden;
}
.ambient-bg .orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(140px);
  opacity: 0.10;
  animation: orbDrift 25s ease-in-out infinite alternate;
}
.orb-1 {
  width: 700px; height: 700px;
  background: radial-gradient(circle, #22c55e 0%, transparent 70%);
  top: -250px; left: -150px;
}
.orb-2 {
  width: 550px; height: 550px;
  background: radial-gradient(circle, #3b82f6 0%, transparent 70%);
  bottom: -200px; right: -120px;
  animation-delay: -8s;
  animation-duration: 30s;
}
.orb-3 {
  width: 400px; height: 400px;
  background: radial-gradient(circle, #f59e0b 0%, transparent 70%);
  top: 45%; left: 55%;
  transform: translate(-50%, -50%);
  animation-delay: -15s;
  animation-duration: 35s;
  opacity: 0.04;
}
@keyframes orbDrift {
  0% { transform: translate(0, 0) scale(1); }
  33% { transform: translate(40px, -30px) scale(1.05); }
  66% { transform: translate(-20px, 40px) scale(0.97); }
  100% { transform: translate(30px, -20px) scale(1.02); }
}

/* ===== Hero ===== */
.hero {
  text-align: center;
  padding: 64px 0 40px;
  position: relative;
  z-index: 1;
}
.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 18px;
  border-radius: 9999px;
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(34, 197, 94, 0.15);
  font-size: 12px;
  font-weight: 500;
  color: #22c55e;
  margin-bottom: 24px;
}
.hero-badge .pulse-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 8px rgba(34, 197, 94, 0.25);
  animation: pulse 2.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(0.85); }
}
.hero h1 {
  font-size: clamp(32px, 5.5vw, 52px);
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -1px;
  margin-bottom: 16px;
  background: linear-gradient(135deg, #f1f5f9 0%, #cbd5e1 40%, #22c55e 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.hero p {
  font-size: 15px;
  color: #94a3b8;
  max-width: 520px;
  margin: 0 auto 40px;
  line-height: 1.7;
}

/* ===== Quick Actions ===== */
.quick-actions {
  display: flex;
  justify-content: center;
  gap: 16px;
  flex-wrap: wrap;
}
.action-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 24px;
  border-radius: 14px;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.08);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(.16,1,.3,1);
  color: #f1f5f9;
}
.action-card:hover {
  background: rgba(20, 30, 55, 0.75);
  border-color: rgba(148, 163, 184, 0.16);
  transform: translateY(-2px);
  box-shadow: 0 8px 32px rgba(0,0,0,0.25);
}
.action-card:active { transform: translateY(0); }
.action-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: transform 0.2s cubic-bezier(.16,1,.3,1);
}
.action-card:hover .action-icon { transform: scale(1.1); }
.action-icon.green { background: rgba(34,197,94,0.12); color: #22c55e; }
.action-icon.gold { background: rgba(245,158,11,0.12); color: #f59e0b; }
.action-icon.blue { background: rgba(59,130,246,0.12); color: #3b82f6; }
.action-label { font-size: 14px; font-weight: 600; }
.action-sublabel { font-size: 11px; color: #475569; margin-top: 1px; }

/* ===== Stats Bar ===== */
.stats-bar {
  display: flex;
  justify-content: center;
  gap: 64px;
  padding: 40px 0;
  margin-top: 16px;
  position: relative;
  z-index: 1;
}
.stat-item { text-align: center; }
.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #f1f5f9;
}
.stat-value .accent { color: #22c55e; }
.stat-label {
  font-size: 11px;
  color: #475569;
  font-weight: 500;
  letter-spacing: 0.5px;
  text-transform: uppercase;
  margin-top: 2px;
}

/* ===== Section Blocks ===== */
.section-block {
  position: relative;
  z-index: 1;
  margin-top: 48px;
}
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}
.section-header h2 {
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.3px;
  display: flex;
  align-items: center;
  gap: 8px;
  color: #f1f5f9;
}
.section-bar {
  width: 3px;
  height: 18px;
  border-radius: 2px;
  background: linear-gradient(180deg, #22c55e, #3b82f6);
}

/* ===== Source Grid ===== */
.source-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 16px;
}
.source-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 24px 16px 16px;
  border-radius: 14px;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.08);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(.16,1,.3,1);
  position: relative;
  overflow: hidden;
  opacity: 0;
  transform: translateY(12px);
  animation: fadeUp 0.4s cubic-bezier(.16,1,.3,1) forwards;
}
.source-card::before {
  content: '';
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at 50% 0%, var(--card-glow, rgba(34,197,94,0.06)), transparent 70%);
  opacity: 0;
  transition: opacity 0.2s;
}
.source-card:hover::before { opacity: 1; }
.source-card:hover {
  border-color: rgba(148, 163, 184, 0.16);
  transform: translateY(-4px);
  box-shadow: 0 12px 40px rgba(0,0,0,0.25);
}
.source-card:active { transform: translateY(-1px); }
.source-logo {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 700;
  color: #fff;
  position: relative;
  z-index: 1;
  transition: transform 0.2s cubic-bezier(.34,1.56,.64,1);
}
.source-card:hover .source-logo { transform: scale(1.08); }
.source-name {
  font-size: 12px;
  font-weight: 600;
  text-align: center;
  color: #f1f5f9;
  position: relative;
  z-index: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

/* ===== Featured Grid ===== */
.featured-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 16px;
}
.featured-card {
  padding: 24px;
  border-radius: 14px;
  background: rgba(15, 23, 42, 0.45);
  border: 1px solid rgba(148, 163, 184, 0.08);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(.16,1,.3,1);
  display: flex;
  flex-direction: column;
  gap: 8px;
  opacity: 0;
  transform: translateY(12px);
  animation: fadeUp 0.4s cubic-bezier(.16,1,.3,1) forwards;
}
.featured-card:hover {
  background: rgba(20, 30, 55, 0.75);
  border-color: rgba(148, 163, 184, 0.16);
  transform: translateY(-2px);
  box-shadow: 0 8px 32px rgba(0,0,0,0.2);
}
.news-tag {
  display: inline-flex;
  align-self: flex-start;
  padding: 3px 10px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
}
.rec-tag {
  background: rgba(34,197,94,0.12);
  color: #22c55e;
}
.news-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.6;
  color: #f1f5f9;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.news-meta {
  font-size: 12px;
  color: #475569;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: auto;
}
.news-meta .dot {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: #475569;
}

/* ===== Search & Filters ===== */
.search-bar {
  margin-bottom: 16px;
}
.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.filter-bar .el-select {
  min-width: 140px;
  flex: 1;
}

/* ===== News List ===== */
.news-list {
  min-height: 200px;
}
.pagination-wrapper {
  display: flex;
  justify-content: center;
  margin-top: 24px;
  padding-bottom: 16px;
}

/* ===== Animations ===== */
@keyframes fadeUp {
  to { opacity: 1; transform: translateY(0); }
}
.fade-up {
  opacity: 0;
  transform: translateY(16px);
  animation: fadeUp 0.5s cubic-bezier(.16,1,.3,1) forwards;
}

/* ===== Responsive ===== */
@media (max-width: 768px) {
  /* Reduce ambient orb sizes for performance */
  .orb-1 { width: 350px; height: 350px; }
  .orb-2 { width: 280px; height: 280px; }
  .orb-3 { display: none; }

  .hero { padding: 36px 0 20px; }
  .hero h1 { font-size: 26px; letter-spacing: -0.5px; }
  .hero p { font-size: 14px; margin-bottom: 28px; }
  .hero-badge { font-size: 11px; padding: 5px 14px; margin-bottom: 18px; }

  .quick-actions { flex-direction: column; align-items: stretch; gap: 10px; }
  .action-card { padding: 14px 18px; gap: 12px; }
  .action-icon { width: 36px; height: 36px; border-radius: 8px; }
  .action-label { font-size: 13px; }
  .action-sublabel { font-size: 10px; }

  .stats-bar { gap: 24px; flex-wrap: wrap; padding: 28px 0; }
  .stat-value { font-size: 22px; }
  .stat-label { font-size: 10px; }

  .section-block { margin-top: 32px; }
  .section-header { margin-bottom: 16px; }
  .section-header h2 { font-size: 16px; }

  .source-grid { grid-template-columns: repeat(auto-fill, minmax(90px, 1fr)); gap: 8px; }
  .source-card { padding: 16px 8px 10px; border-radius: 10px; }
  .source-logo { width: 38px; height: 38px; font-size: 13px; border-radius: 8px; }
  .source-name { font-size: 11px; }

  .featured-grid { grid-template-columns: 1fr; }
  .featured-card { padding: 18px; border-radius: 10px; }

  .search-bar { margin-bottom: 12px; }
  .filter-bar { flex-direction: column; gap: 8px; margin-bottom: 14px; }
  .filter-bar .el-select { width: 100%; }

  .pagination-wrapper { overflow-x: auto; justify-content: flex-start; padding: 16px 0; }
}

@media (max-width: 480px) {
  .orb-1, .orb-2, .orb-3 { display: none; }

  .hero { padding: 24px 0 16px; }
  .hero h1 { font-size: 22px; }
  .hero p { font-size: 13px; margin-bottom: 20px; line-height: 1.6; }
  .hero-badge { font-size: 10px; padding: 4px 12px; margin-bottom: 14px; }

  .quick-actions { gap: 8px; }
  .action-card { padding: 12px 14px; gap: 10px; border-radius: 10px; }
  .action-icon { width: 32px; height: 32px; }
  .action-icon svg { width: 16px; height: 16px; }
  .action-label { font-size: 13px; }

  .stats-bar { gap: 16px; padding: 20px 0; }
  .stat-value { font-size: 20px; }
  .stat-label { font-size: 9px; }

  .section-block { margin-top: 24px; }
  .section-header h2 { font-size: 15px; }

  .source-grid { grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .source-card { padding: 12px 6px 8px; gap: 6px; }
  .source-logo { width: 34px; height: 34px; font-size: 12px; }
  .source-name { font-size: 10px; }

  .featured-card { padding: 14px; gap: 6px; }
  .news-title { font-size: 13px; }
  .news-meta { font-size: 11px; }
}
</style>

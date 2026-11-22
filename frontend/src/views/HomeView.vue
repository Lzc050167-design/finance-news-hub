<template>
  <div class="editorial-home reading-home">
    <div v-if="newNewsCount" class="news-notice" role="status"><span>有 {{ newNewsCount }} 条新资讯</span><button @click="refreshForNew">刷新资讯 ↗</button><button aria-label="关闭更新提示" @click="newNewsCount = 0">×</button></div>
    <section class="editorial-hero reading-hero">
      <WhiteParticleField />
      <div class="hero-copy">
        <p class="eyebrow"><span class="signal-dot"></span> THE FNH JOURNAL / 财经 · 科技 · 世界</p>
        <h1>读懂变化，<br><span>看见更大的世界</span><em>↗</em></h1>
        <p class="hero-description">连接全球信息源，在信息与洞察之间，建立你的阅读秩序。</p>
        <div class="hero-actions"><button class="fnh-button primary" @click="scrollToNews">进入阅读工作台 <span>↘</span></button><router-link to="/agent" class="hero-assistant">与 AI 一起解读 →</router-link></div>
      </div>
      <div class="journal-cover" aria-hidden="true">
        <div class="cover-top"><span>FNH / PERSPECTIVES</span><span>每日视野</span></div>
        <div class="perspective-art"><div class="perspective-globe"><i></i><i></i><i></i><i></i><i></i><i></i><span class="art-axis"></span><span class="art-point"></span></div></div>
        <div class="cover-bottom"><strong>信息有源。<br>思考无界。</strong><span>CONNECT THE DOTS.<br>EXPAND YOUR VIEW.</span></div>
      </div>
    </section>
    <div class="edition-strip"><span>{{ editionDate }} <span class="edition-label">/ YOUR DAILY PERSPECTIVE</span></span><div class="edition-facts"><span>{{ sources.length || '—' }} 个信息源</span><span>北京时间</span><span>有来源的洞察</span></div></div>
    <div id="news" ref="newsRef" class="reading-workspace">
      <aside class="reading-nav" aria-label="阅读导航">
        <p class="eyebrow">MY WORKSPACE</p>
        <nav class="reading-sections">
          <button :class="{ active: mode === 'all' && filters.range !== 'today' }" @click="switchMode('all')"><span>◎ 全部资讯</span><span>↗</span></button>
          <button :class="{ active: mode === 'all' && filters.range === 'today' }" @click="showToday"><span>◷ 今日简报</span><span>北京时间</span></button>
          <button :class="{ active: mode === 'saved' }" @click="switchMode('saved')"><span>☆ 稍后读</span><span>{{ saved.length }}</span></button>
        </nav>
        <p class="local-storage-note">稍后读仅保存在此浏览器，最多 100 条，不会同步到账号。</p>
        <section id="sources" class="source-directory reading-sources">
          <div class="sidebar-heading"><h2>信息源</h2><span>{{ sources.length }}</span></div>
          <label class="source-search"><span>⌕</span><input v-model="sourceQuery" aria-label="查找信息源" placeholder="查找信息源"></label>
          <div class="reading-source-list">
            <button class="directory-source" :class="{ active: !filters.source }" :aria-pressed="!filters.source" @click="setFilter('source', '')"><span class="source-monogram">◎</span>全部信息源</button>
            <button v-for="source in visibleSources" :key="source.id" class="directory-source" :class="{ active: filters.source === String(source.id) }" :aria-pressed="filters.source === String(source.id)" @click="setFilter('source', String(source.id))"><span class="source-monogram">{{ source.name.slice(0, 1).toUpperCase() }}</span><span>{{ source.name }}</span></button>
            <p v-if="sourceQuery && !visibleSources.length" class="quiet-label">没有匹配的信息源</p>
          </div>
        </section>
      </aside>
      <section class="reading-stream" aria-labelledby="news-heading">
        <div class="section-heading"><div><p class="eyebrow">THE READING DESK</p><h2 id="news-heading">{{ mode === 'saved' ? '稍后读' : filters.range === 'today' ? '今日简报' : '资讯工作台' }}</h2></div><span class="quiet-label" role="status">{{ total }} 条{{ mode === 'saved' ? '已保存' : '资讯' }}</span></div>
        <form class="news-search" role="search" @submit.prevent="search"><span aria-hidden="true">⌕</span><input v-model="searchDraft" type="search" maxlength="200" aria-label="搜索新闻" placeholder="搜索事件、公司或关键词…" @keydown.enter.prevent="search"><button type="submit">搜索 ↵</button></form>
        <div class="category-tabs" aria-label="新闻分类"><button :class="{ active: !filters.category }" :aria-pressed="!filters.category" @click="setFilter('category', '')">全部分类</button><button v-for="category in categories" :key="category.id" :class="{ active: filters.category === category.slug }" :aria-pressed="filters.category === category.slug" @click="setFilter('category', category.slug)">{{ category.name }}</button></div>
        <div class="reading-filterbar">
          <label>时间<select :value="filters.range" aria-label="时间范围" @change="setFilter('range', ($event.target as HTMLSelectElement).value)"><option value="all">全部时间</option><option value="today">今天 · 北京时间</option><option value="7d">最近 7 天</option><option value="30d">最近 30 天</option></select></label>
          <label>排序<select :value="filters.sort" aria-label="新闻排序" @change="setFilter('sort', ($event.target as HTMLSelectElement).value)"><option value="published_desc">最新优先</option><option value="published_asc">最早优先</option></select></label>
          <button class="density-button" :aria-pressed="dense" @click="dense = !dense">{{ dense ? '☷ 紧凑' : '☰ 舒展' }}</button>
        </div>
        <div v-if="activeFilters.length" class="reading-chips" aria-label="当前筛选"><button v-for="filter in activeFilters" :key="filter.key" :aria-label="'移除筛选：' + filter.label" @click="setFilter(filter.key, filter.reset)">{{ filter.label }} ×</button><button @click="clearFilters">清除全部</button></div>
        <div v-if="metadataError" class="news-error" role="alert">分类或来源加载失败。<button @click="loadMetadata">重试</button></div>
        <div v-if="storageError" class="news-error" role="alert">{{ storageError }}</div>
        <p v-if="mode === 'saved'" class="reading-hint">仅此浏览器保存 · 摘要快照；打开全文时将读取网站上的最新内容。</p>
        <div v-if="errorMessage" class="news-error" role="alert">{{ errorMessage }}<button @click="fetchNews">重新加载 ↻</button></div>
        <div v-if="loading" class="news-skeleton" aria-label="正在加载新闻"><div v-for="n in 3" :key="n"><i></i><i></i><i></i></div></div>
        <div v-else class="reading-items" :class="{ dense }">
          <article v-for="(item, index) in displayedNews" :key="item.id" class="reading-item" :class="{ selected: selectedNews?.id === item.id }">
            <span class="journal-index" aria-hidden="true">{{ String((filters.page - 1) * 10 + index + 1).padStart(2, '0') }}</span>
            <div class="reading-item-kicker"><span>{{ item.category_name || '综合资讯' }}</span><span>{{ item.source_name }}</span></div>
            <router-link :to="'/news/' + item.id" class="reading-title"><h3>{{ item.title }}</h3></router-link>
            <p class="reading-summary">{{ plainText(item.summary) || '这条资讯暂未提供摘要，打开全文了解更多。' }}</p>
            <div class="reading-item-footer"><time>{{ beijingDate(item.published_at) }}</time><div><button :aria-label="'速览：' + item.title" :aria-pressed="selectedNews?.id === item.id" @click="preview(item)">速览 ↗</button><button :aria-label="(isSaved(item.id) ? '移出稍后读：' : '稍后读：') + item.title" :aria-pressed="isSaved(item.id)" @click="toggle(item)">{{ isSaved(item.id) ? '★ 已保存' : '☆ 稍后读' }}</button></div></div>
          </article>
        </div>
        <div v-if="!loading && !errorMessage && !displayedNews.length" class="news-empty"><span>◎</span><h3>{{ mode === 'saved' && !saved.length ? '把值得再读的资讯留在这里' : '当前条件下没有资讯' }}</h3><p>{{ mode === 'saved' && !saved.length ? '点击新闻下方的「稍后读」即可保存。' : '试试放宽时间、来源或分类条件。' }}</p><button class="fnh-button secondary" @click="mode === 'saved' && !saved.length ? switchMode('all') : clearFilters()">{{ mode === 'saved' && !saved.length ? '浏览资讯' : '清除筛选' }}</button></div>
        <div v-if="total > 0" class="news-pagination"><span>第 {{ filters.page }} / {{ Math.max(1, Math.ceil(total / 10)) }} 页</span><div><button :disabled="filters.page <= 1 || loading" aria-label="上一页" @click="changePage(filters.page - 1)">← 上一页</button><button :disabled="filters.page * 10 >= total || loading" aria-label="下一页" @click="changePage(filters.page + 1)">下一页 →</button></div></div>
      </section>
      <aside ref="contextRef" class="reading-context" aria-label="资讯速览与 AI 解读">
        <section v-if="selectedNews" class="reading-preview" aria-labelledby="preview-heading">
          <div class="preview-top"><p class="eyebrow">QUICK READ</p><button aria-label="关闭速览" @click="selectedNews = null">×</button></div>
          <p class="reading-preview-source">{{ selectedNews.source_name }} · {{ beijingDate(selectedNews.published_at) }}</p>
          <h2 id="preview-heading">{{ selectedNews.title }}</h2><p class="preview-summary">{{ plainText(selectedNews.summary) || '暂无摘要，请打开全文。' }}</p>
          <router-link :to="'/news/' + selectedNews.id" class="fnh-button secondary">阅读全文与评论 ↗</router-link>
          <button v-if="authStore.isLoggedIn" class="preview-ai" @click="askAbout(selectedNews)">✳ 让 AI 检索相关背景 →</button><router-link v-else to="/login" class="preview-ai">登录后使用 AI 解读 →</router-link>
          <p class="reading-hint">速览展示新闻摘要，不是 AI 生成结论。</p>
        </section>
        <section v-else class="assistant-panel"><div class="assistant-panel-top"><span class="ai-symbol">✳</span><span class="eyebrow">FNH INTELLIGENCE</span></div><h2>看见信息<br>也看清来处</h2><p>点击资讯「速览」快速阅读摘要；使用 AI 追问背景，并沿着引用返回来源。</p><router-link to="/agent">打开智能助手 <span>↗</span></router-link></section>
        <section v-if="authStore.isLoggedIn && recommendedNews.length" class="reading-recommendations"><p class="eyebrow">FOR YOU · 为你推荐</p><router-link v-for="item in recommendedNews" :key="item.id" :to="'/news/' + item.id"><span>{{ item.source_name }}</span><h3>{{ item.title }}</h3></router-link></section>
        <div class="reading-note"><span class="eyebrow">A LITTLE MORE CONTEXT</span><p>保持好奇<br>也保留判断</p><span>AI 分析仅供参考，不构成投资建议</span></div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getNewsList, getCategories, getSources, getRecommendedNews } from '@/api/news'
import { useAuthStore } from '@/stores/auth'
import { useReadingList } from '@/composables/useReadingList'
import { parseFilters, filterQuery, newsParams, filterSaved, plainText, beijingDate } from '@/utils/reading'
import type { ReadingFilters } from '@/utils/reading'
import type { NewsItem, Category, Source } from '@/types'
import WhiteParticleField from '@/components/WhiteParticleField.vue'
import '@/styles/reading-workspace.css'


const authStore = useAuthStore(), route = useRoute(), router = useRouter()
const { saved, storageError, toggle } = useReadingList()
const filters = computed(() => parseFilters(route.query))
const mode = computed(() => route.query.view === 'saved' ? 'saved' : 'all')
const searchDraft = ref(filters.value.keyword), sourceQuery = ref(''), dense = ref(false)
const newsRef = ref<HTMLElement>(), contextRef = ref<HTMLElement>()
const selectedNews = ref<NewsItem | null>(null)
const newsList = ref<NewsItem[]>([]), recommendedNews = ref<NewsItem[]>([])
const categories = ref<Category[]>([]), sources = ref<Source[]>([])
const loading = ref(false), errorMessage = ref(''), metadataError = ref(false), serverTotal = ref(0)
const editionDate = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())
const visibleSources = computed(() => sources.value.filter(source => source.name.toLowerCase().includes(sourceQuery.value.trim().toLowerCase())))
const savedResults = computed(() => filterSaved(saved.value, filters.value))
const total = computed(() => mode.value === 'saved' ? savedResults.value.length : serverTotal.value)
const displayedNews = computed(() => mode.value === 'saved' ? savedResults.value.slice((filters.value.page - 1) * 10, filters.value.page * 10) : newsList.value)
const isSaved = (id: number) => saved.value.some(item => item.id === id)
const activeFilters = computed(() => {
  const f = filters.value
  return [
    { key: 'keyword', label: f.keyword && '关键词：' + f.keyword, reset: '' },
    { key: 'category', label: f.category && (categories.value.find(c => c.slug === f.category)?.name || f.category), reset: '' },
    { key: 'source', label: f.source && (sources.value.find(s => String(s.id) === f.source)?.name || '来源 ' + f.source), reset: '' },
    { key: 'range', label: f.range !== 'all' && ({ today: '今天 · 北京时间', '7d': '最近 7 天', '30d': '最近 30 天' }[f.range]), reset: 'all' },
    { key: 'sort', label: f.sort === 'published_asc' && '最早优先', reset: 'published_desc' },
  ].filter(entry => entry.label)
})
function updateFilters(changes: Partial<ReadingFilters>, view: 'all' | 'saved' = mode.value) {
  router.push({ path: '/', query: { ...filterQuery({ ...filters.value, ...changes }), view: view === 'saved' ? 'saved' : undefined }, hash: '#news' })
}
function setFilter(key: string, value: string) { updateFilters({ [key]: value, page: 1 }) }
function search() { setFilter('keyword', searchDraft.value.trim().slice(0, 200)) }
function clearFilters() { updateFilters(parseFilters({})) }
function switchMode(view: 'all' | 'saved') { updateFilters(parseFilters({}), view) }
function showToday() { updateFilters({ ...parseFilters({}), range: 'today' }, 'all') }
function changePage(page: number) { updateFilters({ page }); scrollToNews() }
function scrollToNews() { newsRef.value?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }) }
async function preview(item: NewsItem) {
  selectedNews.value = item
  await nextTick()
  if (window.innerWidth < 1180) contextRef.value?.scrollIntoView({ block: 'start', behavior: 'auto' })
}
function askAbout(item: NewsItem) {
  router.push({ path: '/agent', query: { question: '请检索与「' + item.title.slice(0, 500) + '」相关的新闻，梳理背景、区分事实与分析，并给出可核对的引用。若没有查到，请明确说明。' } })
}
let requestId = 0, disposed = false
async function fetchNews() {
  const id = ++requestId
  errorMessage.value = ''
  selectedNews.value = null
  if (mode.value === 'saved') { loading.value = false; return }
  loading.value = true
  try {
    const response = await getNewsList(newsParams(filters.value))
    if (disposed || id !== requestId) return
    newsList.value = response.data.items; serverTotal.value = response.data.total
    const lastPage = Math.max(1, Math.ceil(serverTotal.value / 10))
    if (filters.value.page > lastPage) updateFilters({ page: lastPage })
  } catch { if (!disposed && id === requestId) { newsList.value = []; serverTotal.value = 0; errorMessage.value = '资讯加载失败，请重试。' } }
  finally { if (!disposed && id === requestId) loading.value = false }
}
async function loadMetadata() {
  metadataError.value = false
  const results = await Promise.allSettled([getCategories(), getSources()])
  if (disposed) return
  if (results[0].status === 'fulfilled') categories.value = results[0].value.data
  if (results[1].status === 'fulfilled') sources.value = results[1].value.data
  metadataError.value = results.some(result => result.status === 'rejected')
}
async function fetchRecommendations() {
  const token = authStore.token
  if (!authStore.isLoggedIn) { recommendedNews.value = []; return }
  try { const result = await getRecommendedNews(3); if (!disposed && token === authStore.token) recommendedNews.value = result.data }
  catch { /* Recommendations are optional; main feed remains usable. */ }
}
watch(() => route.query, () => { searchDraft.value = filters.value.keyword; fetchNews() })
watch(() => savedResults.value.length, () => { if (mode.value === 'saved' && filters.value.page > Math.max(1, Math.ceil(total.value / 10))) updateFilters({ page: Math.max(1, Math.ceil(total.value / 10)) }) })

// Preserve the existing production protocol; clean up reconnects on navigation/logout.
let socket: WebSocket | null = null
let reconnect: ReturnType<typeof setTimeout> | undefined, ping: ReturnType<typeof setInterval> | undefined
const newNewsCount = ref(0)
function stopWS() {
  clearTimeout(reconnect); clearInterval(ping)
  if (socket) { socket.onclose = null; socket.onmessage = null; socket.onerror = null; socket.close(); socket = null }
}
function connectWS() {
  stopWS()
  if (disposed || !authStore.token) return
  const connection = new WebSocket((location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host + '/ws/news?token=' + encodeURIComponent(authStore.token))
  socket = connection
  connection.onmessage = event => {
    try { const message = JSON.parse(event.data); if (message.type === 'new_news' && message.data) newNewsCount.value += Number(message.data.new_count) > 0 ? Number(message.data.new_count) : 1 } catch { /* Malformed notification. */ }
  }
  connection.onclose = event => { clearInterval(ping); socket = null; if (!disposed && event.code !== 4001 && authStore.token) reconnect = setTimeout(connectWS, 5000) }
  connection.onerror = () => connection.close()
  ping = setInterval(() => { if (connection.readyState === WebSocket.OPEN) connection.send('ping') }, 30000)
}
function refreshForNew() { newNewsCount.value = 0; if (mode.value === 'saved' || filters.value.page !== 1) switchMode('all'); else fetchNews(); fetchRecommendations() }
watch(() => authStore.token, () => { connectWS(); fetchRecommendations() })
onMounted(() => { fetchNews(); loadMetadata(); fetchRecommendations(); connectWS() })
onUnmounted(() => { disposed = true; requestId++; stopWS() })
</script>

<style>
/* FNH Journal: original implementation inspired by the editorial hierarchy and
   responsive navigation of Awwwards' St. Louis Magazine and Aerospace Global News.
   Deliberately scoped to the reading home to preserve account and research UI. */
.reading-home { --journal-accent:#ed956d; --journal-line:#343731; max-width:1512px; padding:0 48px; }
.reading-home .reading-hero { min-height:344px; display:grid; grid-template-columns:minmax(0,1fr) 360px; gap:48px; border-bottom:0; }
.reading-home .hero-copy { padding:40px 0 34px; }
.reading-home .hero-copy .eyebrow { font-size:10px; letter-spacing:2px; color:#b8b9b1; }
.reading-home .hero-copy h1 { position:relative; width:fit-content; font-family:"Noto Serif SC","Songti SC",SimSun,serif; font-size:clamp(36px,4.1vw,60px); font-weight:500; letter-spacing:1px; line-height:1.32; margin:22px 0 16px; color:#f0eee6; }
.reading-home .hero-copy h1 span { display:inline; margin:0; color:#f0eee6; }
.reading-home .hero-copy h1 em { display:inline-block; font-family:Arial,sans-serif; font-size:.72em; font-style:normal; margin-left:18px; color:var(--journal-accent); vertical-align:top; }
.reading-home .hero-description { font-size:13px; color:#aeb2ac; line-height:1.9; margin:0 0 22px; }
.reading-home .hero-actions { gap:25px; }
.reading-home .fnh-button.primary { background:#edece2; color:#171b17; border-radius:2px; padding:11px 16px; font-size:12px!important; }
.reading-home .fnh-button.primary:hover { background:#fff; transform:translateY(-2px); }
.reading-home .hero-assistant { font-size:12px; }
.journal-cover { min-height:380px; align-self:center; display:flex; flex-direction:column; gap:12px; margin:20px 0; position:relative; overflow:hidden; background:#e8e8dc; color:#242b23; padding:20px 22px; }
.cover-top,.cover-bottom { display:flex; justify-content:space-between; position:relative; z-index:1; }
.cover-top { font:9px/1.5 ui-monospace,monospace; letter-spacing:1px; }
.cover-top span:last-child { letter-spacing:2px; }
.cover-bottom { align-items:flex-end; margin-top:auto; }
.cover-bottom strong { font-family:"Songti SC",SimSun,serif; font-size:23px; line-height:1.5; font-weight:500; }
.cover-bottom>span { font:8px/1.8 ui-monospace,monospace; text-align:right; letter-spacing:1px; }
.perspective-art { position:relative; width:225px; max-width:100%; aspect-ratio:1; flex-shrink:0; align-self:center; }
.perspective-globe { position:absolute; inset:0; transform:rotate(-28deg); }
.perspective-art i { position:absolute; inset:10px; border:1px solid #566650; border-radius:50%; }
.perspective-art i:nth-child(2) { transform:scaleX(.78); }
.perspective-art i:nth-child(3) { transform:scaleX(.5); }
.perspective-art i:nth-child(4) { transform:scaleX(.2); }
.perspective-art i:nth-child(5) { transform:scaleY(.68); }
.perspective-art i:nth-child(6) { transform:scaleY(.3); }
.art-axis { position:absolute; height:1px; background:#59634e; width:116%; top:50%; left:-8%; transform:rotate(-22deg); }
.art-point { position:absolute; width:26px; height:26px; border-radius:50%; background:#d36943; top:34%; right:6px; box-shadow:0 0 0 6px #e8e8dc; }
.reading-home .edition-strip { border-top:1px solid #9b9d91; border-bottom:1px solid var(--journal-line); min-height:48px; font-size:10px; }
.reading-home .edition-label { letter-spacing:1.7px; font-size:8px; }
.reading-home .edition-facts { color:#b9bdb4; }
.reading-home .reading-workspace { grid-template-columns:184px minmax(0,1fr) 270px; gap:32px; padding-top:30px; }
.reading-home .reading-nav { padding-right:22px; border-color:var(--journal-line); }
.reading-home .reading-nav>.eyebrow { font-size:9px; color:#a9b0a4; letter-spacing:1.7px; }
.reading-home .reading-sections { gap:3px; margin-top:16px; }
.reading-home .reading-sections button { padding:12px 9px; border-radius:2px; font-size:12px; }
.reading-home .reading-sections button.active { border-color:#3e4a37; background:#252d22; color:#dae6cc; }
.reading-home .source-search { border-radius:2px; }
.reading-home .reading-source-list .directory-source { font-size:11px!important; min-height:40px; }
.reading-home .source-monogram { background:#242923; border-color:#3b4536; color:#c6cfba; border-radius:2px; }
.reading-home .section-heading { margin-bottom:18px; }
.reading-home .section-heading .eyebrow { font-size:9px; letter-spacing:1.7px; color:var(--journal-accent); }
.reading-home .section-heading h2 { font-family:"Noto Serif SC","Songti SC",SimSun,serif; font-size:28px; font-weight:500; letter-spacing:1px; }
.reading-home .news-search { background:#161a17; border-color:#383e36; border-radius:2px; padding:0 13px; gap:10px; }
.reading-home .news-search input { font-size:12px; }
.reading-home .news-search button { color:#d6d9cf; }
.reading-home .category-tabs { gap:4px; margin-top:16px; overflow-x:auto; flex-wrap:nowrap; }
.reading-home .category-tabs button { border-radius:2px; font-size:11px; padding:8px 11px; flex-shrink:0; }
.reading-home .category-tabs button.active { background:#edece2; border-color:#edece2; color:#171b17; }
.reading-home .reading-filterbar { padding-top:5px; padding-bottom:14px; border-color:var(--journal-line); }
.reading-home .reading-filterbar select,.reading-home .density-button { background:transparent; border-color:#3a3f37; border-radius:2px; color:#b9c0b1; }
.reading-home .reading-filterbar select option { background:#161a17; color:#eee; }
.reading-home .reading-item { position:relative; padding:24px 0 22px 38px; border-color:var(--journal-line); transition:background .2s; }
.reading-home .reading-item:hover { background:#ffffff03; }
.journal-index { position:absolute; left:0; top:23px; font:11px/1.5 ui-monospace,monospace; color:#8b9485; }
.reading-home .reading-item-kicker { font-size:10px; gap:10px; margin-bottom:10px; }
.reading-home .reading-item-kicker span:first-child { color:var(--journal-accent); }
.reading-home .reading-item-kicker span+span::before { content:'/'; color:#747e6b; margin-right:10px; }
.reading-home .reading-title h3 { font-size:19px; font-weight:550; letter-spacing:0; line-height:1.7; color:#e8e9e1; }
.reading-home .reading-title:hover h3 { color:#f1bb95; }
.reading-home .reading-summary { font-size:12px; line-height:1.95; color:#a2aaa0; }
.reading-home .reading-item-footer { color:#909b8d; }
.reading-home .reading-item-footer button { min-height:30px; padding:4px; }
.reading-home .reading-item.selected { background:#1a211a; border-color:#738466; }
.reading-home .reading-items.dense .reading-item { padding-left:38px; }
.reading-home .reading-items.dense .journal-index { top:16px; }
.reading-home .assistant-panel { border:1px solid #536148; border-radius:2px; background:#202a20; padding:25px; }
.reading-home .assistant-panel-top { align-items:center; }
.reading-home .assistant-panel .ai-symbol { background:transparent; border:0; color:#cedcbd; font-size:32px; }
.reading-home .assistant-panel .eyebrow { font-size:8px; color:#c0ceb0; letter-spacing:1.5px; }
.reading-home .assistant-panel h2 { font-family:"Songti SC",SimSun,serif; font-weight:500; font-size:30px; line-height:1.5; color:#e7eadd; margin:20px 0 16px; }
.reading-home .assistant-panel p { color:#b9c3b2; line-height:2; }
.reading-home .assistant-panel>a { color:#e4ecd9; border-top:1px solid #526047; padding-top:18px; }
.reading-home .reading-note { border:0; border-top:1px solid var(--journal-line); padding:22px 0; }
.reading-home .reading-note p { font-family:"Songti SC",SimSun,serif; font-size:27px; line-height:1.6; color:#bfc8b7; }
.reading-home .reading-preview { border-color:#59664e; border-radius:2px; background:#1a221a; }
.reading-home .reading-preview h2 { font-family:"Songti SC",SimSun,serif; font-size:21px; }
.reading-home :is(input,button,select,a):focus-visible { outline:2px solid #efb389; outline-offset:4px; }
@media (min-width:1500px) { .reading-home .reading-workspace { grid-template-columns:200px minmax(0,1fr) 286px; gap:40px; } }
@media (max-width:1179px) {
  .reading-home { padding:0 28px; }
  .reading-home .reading-hero { grid-template-columns:minmax(0,1fr) 290px; gap:28px; }
  .journal-cover { min-height:368px; padding:18px; }
  .reading-home .reading-workspace { grid-template-columns:166px minmax(0,1fr); gap:25px; }
}
@media (max-width:800px) and (min-width:701px) {
  .reading-home .reading-hero { grid-template-columns:minmax(0,1fr) 220px; gap:20px; }
  .reading-home .hero-copy h1 { font-size:35px; }
  .reading-home .hero-copy h1 em { margin-left:8px; }
  .cover-bottom>span { display:none; }
  .journal-cover { min-height:330px; }
}
@media (max-width:700px) {
  .reading-home { padding:0 20px; }
  .reading-home .reading-hero { grid-template-columns:minmax(0,1fr); gap:0; min-height:0; }
  .reading-home .hero-copy { padding:32px 0 28px; }
  .reading-home .hero-copy .eyebrow { font-size:8px; letter-spacing:1.1px; }
  .reading-home .hero-copy h1 { font-size:clamp(29px,7.7vw,47px); line-height:1.45; letter-spacing:0; margin:18px 0 12px; }
  .reading-home .hero-copy h1 span { display:inline; }
  .reading-home .hero-copy h1 em { margin-left:9px; }
  .reading-home .hero-description { max-width:100%; font-size:12px; }
  .reading-home .hero-actions { gap:16px; flex-wrap:wrap; }
  .reading-home .hero-assistant { font-size:11px; }
  .journal-cover { display:none; }
  .reading-home .edition-strip { padding:12px 0; gap:8px; }
  .reading-home .reading-workspace { grid-template-columns:minmax(0,1fr); gap:22px; padding-top:20px; }
  .reading-home .reading-nav { padding:0 0 12px; border-right:0; }
  .reading-home .reading-sections { margin:0; gap:6px; }
  .reading-home .reading-sections button { padding:12px 8px; }
  .reading-home .reading-sources { margin-top:14px; }
  .reading-home .reading-source-list .directory-source { min-height:36px; }
  .reading-home .section-heading h2 { font-size:26px; }
  .reading-home .reading-item { padding-left:28px; }
  .reading-home .reading-title h3 { font-size:17px; line-height:1.8; }
  .reading-home .reading-item-footer { font-size:10px; gap:5px; }
  .reading-home .reading-item-footer>div { gap:9px; }
  .reading-home .reading-item-footer button { min-height:36px; }
  .reading-home .reading-items.dense .reading-item { padding-left:28px; }
  .reading-home .category-tabs button { min-height:36px; }
}
@media (prefers-reduced-motion:reduce) { .reading-home * { transition:none!important; } }
</style>


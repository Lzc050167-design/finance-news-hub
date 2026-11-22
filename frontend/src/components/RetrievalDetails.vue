<template>
  <details v-if="entries.length" class="retrieval-details">
    <summary>检索详情 <span>{{ entries.length }} 项 · {{ summary }}</span></summary>
    <div class="retrieval-body">
      <article v-for="(entry, index) in entries" :key="index" class="retrieval-call">
        <h4>{{ entry.legacy ? entry.call.name : (toolNames[entry.call.name] || entry.call.name) }}</h4>
        <p v-if="entry.legacy" class="retrieval-hint">历史记录未提供结构化检索状态，仅展示原工具名和参数。</p>
        <template v-else>
          <p class="retrieval-status"><strong>{{ entry.state.label }}</strong> · {{ entry.call.searched === true ? '已执行检索' : '未执行检索' }} · 结果数量：{{ entry.count }}</p>
          <dl>
            <dt>检索范围</dt><dd><pre>{{ formatData(entry.call.scope, '未提供范围') }}</pre></dd>
            <dt>说明</dt><dd class="retrieval-message">{{ safeMessage(entry.call.message, entry.state.hint) }}</dd>
          </dl>
        </template>
        <dl><dt>参数</dt><dd><pre>{{ formatData(entry.call.arguments, '无参数') }}</pre></dd></dl>
        <div v-if="entry.action" class="retrieval-actions">
          <button v-if="entry.action === 'contact_admin'" type="button" :aria-expanded="Boolean(configHints[index])" @click="configHints[index] = !configHints[index]">查看配置提示</button>
          <button v-else type="button" :disabled="disabled" @click="emit('draft', entry.action, queryFor(entry.call))">{{ actionLabels[entry.action] }}（填入草稿）</button>
          <p v-if="entry.action === 'contact_admin' && configHints[index]" class="retrieval-hint" role="status">模型 API 与联网检索需分别检查。直连千问 qwen-plus 可复用 LLM_API_KEY；独立搜索服务则需配置 WEB_SEARCH_API_KEY 和 WEB_SEARCH_PROVIDER。请管理员确认所用接口及模型支持联网后重试。</p>
        </div>
      </article>
    </div>
  </details>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import type { RetrievalAction, ToolCallInfo } from '@/types'

const props = defineProps<{ calls: ToolCallInfo[]; disabled?: boolean }>()
const emit = defineEmits<{ draft: [action: Exclude<RetrievalAction, 'contact_admin'>, query: string] }>()
const configHints = ref<Record<number, boolean>>({})
const toolNames: Record<string, string> = { search_local_news: '新闻库搜索', get_latest_news: '最新资讯', get_news_sources: '信息源查询', web_search: '网络检索' }
const actionLabels = { retry: '重试检索', refine_query: '调整检索范围', edit_query: '修改提问' }
interface Outcome { label: string; hint: string; action?: RetrievalAction }
const outcomes: Record<string, Outcome> = {
  ok: { label: '检索完成', hint: '检索已完成。' },
  no_results: { label: '未找到结果', hint: '本次检索范围内未找到结果，可调整关键词或扩大时间范围。', action: 'refine_query' },
  related_only: { label: '仅有相关资料', hint: '找到相关资料，但不足以直接回答问题，可调整关键词或检索范围。', action: 'refine_query' },
  not_configured: { label: '联网检索未配置', hint: '尚未执行联网检索，请联系管理员完成配置。', action: 'contact_admin' },
  disabled: { label: '本轮未启用联网', hint: '本轮仅使用本地资料；如需扩大检索，可明确允许联网后重新提问。', action: 'edit_query' },
  invalid_arguments: { label: '检索参数无效', hint: '请修改提问中的关键词、时间或数量要求。', action: 'edit_query' },
  invalid_category: { label: '新闻分类无效', hint: '请修改分类条件，或先查询可用的信息源与分类。', action: 'edit_query' },
  tool_failed: { label: '检索工具失败', hint: '检索未能完成，可稍后重试；这不代表没有相关新闻。', action: 'retry' },
}
const entries = computed(() => props.calls.map(call => {
  // Never infer status/count from legacy, possibly truncated result_summary.
  const legacy = typeof call.status !== 'string' || !call.status.trim()
  const state = !legacy && Object.prototype.hasOwnProperty.call(outcomes, call.status!) ? outcomes[call.status!]! : { label: '状态未知', hint: '未提供可识别的检索状态。' }
  const explicitAction = call.action === 'contact_admin' || Object.prototype.hasOwnProperty.call(actionLabels, call.action || '')
  const action = legacy ? undefined : explicitAction ? call.action! : state.action
  return { call, legacy, state, action, count: Number.isSafeInteger(call.count) && call.count! >= 0 ? call.count : 0 }
}))
const summary = computed(() => [...new Set(entries.value.map(entry => entry.legacy ? '历史记录' : entry.state.label))].join(' / '))

// Hide diagnostic payloads, including multiline Python/JS/Java stacks. Only
// structured user-facing messages are displayed, never result_summary.
function isDiagnostic(value: string) {
  return /traceback|stack\s*trace|\b(?:[\w.]*Error|[\w.]*Exception)\s*[:(]|(?:^|\n)\s*(?:at\s+\S+|File\s+["']|Caused by:)|(?:^|\n)\s*[\w.$]+@https?:\/\//i.test(value)
}
function safeMessage(value: unknown, fallback: string) {
  if (typeof value !== 'string' || !value.trim()) return fallback
  return isDiagnostic(value) ? fallback + ' 诊断信息已隐藏。' : value.slice(0, 600)
}
function formatData(value: unknown, empty: string) {
  if (!value || typeof value !== 'object' || !Object.keys(value).length) return empty
  return JSON.stringify(value, (key, item: unknown) => {
    if (/^(?:stack|stacktrace|traceback|exception|error)$/i.test(key) || (typeof item === 'string' && isDiagnostic(item))) return '诊断信息已隐藏'
    return item
  }, 2)
}
function queryFor(call: ToolCallInfo) {
  const args = call.arguments || {}
  const query = args.query ?? args.keyword
  return typeof query === 'string' && !isDiagnostic(query) ? query.slice(0, 4000) : ''
}
</script>
<style scoped>
.retrieval-details { margin-top:18px; border-top:1px solid #30343a; color:#aeb7c1; font-size:11px; line-height:1.8; }
.retrieval-details summary { cursor:pointer; padding:12px 0; color:#ccb5a3; }
.retrieval-details summary span { margin-left:10px; color:#939da9; }
.retrieval-call { padding:12px 14px; margin-bottom:10px; border:1px solid #343a42; border-radius:5px; background:#15191e; }
.retrieval-call h4 { margin:0 0 8px; font-size:12px; color:#d4c4b8; overflow-wrap:anywhere; }
.retrieval-status,.retrieval-hint { margin:6px 0; }
.retrieval-call dl { margin:9px 0; }
.retrieval-call dt { color:#8e9aa8; margin-top:9px; }
.retrieval-call dd { margin:3px 0 0; }
.retrieval-call pre,.retrieval-message { margin:0; white-space:pre-wrap; overflow-wrap:anywhere; font:inherit; }
.retrieval-actions button { margin:6px 0; padding:5px 10px; border:1px solid #765943; border-radius:4px; background:#2a221c; color:#dfc2ad; font-size:11px!important; }
.retrieval-actions button:disabled { opacity:.5; cursor:not-allowed; }
</style>

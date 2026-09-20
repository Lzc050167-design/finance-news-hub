<template>
  <div class="cited-answer">
    <div class="answer-text"><template v-for="(part, index) in parts" :key="index"><button v-if="part.citation" class="inline-citation" :title="part.citation.title" :aria-label="'查看引用 ' + part.citation.index + '：' + part.citation.title" @click="selectCitation(part.citation.index)">{{ part.text }}</button><span v-else>{{ part.text }}</span></template></div>
    <section v-if="sources.length" class="answer-evidence" aria-label="引用来源">
      <button class="evidence-toggle" :aria-expanded="expanded" @click="expanded = !expanded">{{ sources.length }} 个引用来源 <span>{{ expanded ? '收起 −' : '展开 +' }}</span></button>
      <div v-show="expanded" class="evidence-grid">
        <article v-for="citation in sources" :id="'evidence-' + messageId + '-' + citation.index" :key="citation.index" tabindex="-1" class="evidence-card" :class="{ selected: selected === citation.index }">
          <div class="evidence-meta"><span>[{{ citation.index }}] {{ citation.source || '来源未标注' }}</span><span>{{ citation.origin === 'web' ? '网络检索' : '新闻库' }}</span></div>
          <a v-if="safeCitationHref(citation.url)" :href="safeCitationHref(citation.url)!" target="_blank" rel="noopener noreferrer">{{ citation.title }} ↗</a><span v-else class="evidence-title">{{ citation.title }}</span>
          <time>{{ beijingDate(citation.published_at || null) }}</time><span v-if="!safeCitationHref(citation.url)" class="evidence-unavailable">未提供可用链接</span>
        </article>
      </div>
      <p class="evidence-note">点击编号核对来源。引用支持追溯，不代表 AI 的分析结论已获证实。</p>
    </section>
    <p v-else class="evidence-note">此回答未附可核对的引用，请审慎判断或追问来源。</p>
  </div>
</template>
<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import type { Citation } from '@/types'
import { citationParts, validCitations, safeCitationHref } from '@/utils/citations'
import { beijingDate } from '@/utils/reading'
const props = defineProps<{ content: string; citations?: Citation[] | null; messageId: number | string }>()
const sources = computed(() => validCitations(props.citations || []))
const parts = computed(() => citationParts(props.content, sources.value))
const expanded = ref(true), selected = ref<number | null>(null)
async function selectCitation(index: number) {
  expanded.value = true; selected.value = index
  await nextTick()
  const card = document.getElementById('evidence-' + props.messageId + '-' + index)
  card?.focus({ preventScroll: true }); card?.scrollIntoView({ block: 'nearest', behavior: 'auto' })
}
</script>
<style scoped>
.answer-text { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.95; font-size:14px; color:#d7dadd; }
.inline-citation { display:inline; border:1px solid #66503f; border-radius:4px; padding:0 5px; margin:0 2px; font-size:11px!important; color:#edc3a7; background:#30251d; vertical-align:baseline; }
.answer-evidence { margin-top:22px; }
.evidence-toggle { display:flex; justify-content:space-between; gap:20px; color:#bac0c7; font-size:11px!important; width:100%; border:0; border-top:1px solid #30343a; background:none; padding:14px 0; text-align:left; }
.evidence-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
.evidence-card { border:1px solid #363a40; border-radius:6px; background:#171b20; padding:14px; min-width:0; }
.evidence-card.selected,.evidence-card:focus { border-color:#d6946d; outline:1px solid #d6946d; }
.evidence-meta { display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; font-size:9px; color:#a89b90; margin-bottom:9px; }
.evidence-card a,.evidence-title { display:block; color:#dedad4; line-height:1.7; font-size:12px; overflow-wrap:anywhere; }
.evidence-card a:hover { color:#f0c5ac; }
.evidence-card time,.evidence-unavailable { display:block; font-size:9px; color:#9099a4; margin-top:9px; }
.evidence-note { color:#9099a4; font-size:10px; line-height:1.8; margin-top:12px; }
@media (max-width:700px) { .evidence-grid { grid-template-columns:1fr; } .answer-text { font-size:13px; } }
</style>


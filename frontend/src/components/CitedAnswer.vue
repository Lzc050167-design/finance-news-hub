<template>
  <div class="cited-answer">
    <div class="answer-text">
      <template v-for="(block, blockIndex) in blocks" :key="blockIndex">
        <component :is="block.ordered ? 'ol' : 'ul'" v-if="block.type === 'list'" :start="block.ordered ? block.start : undefined">
          <li v-for="(item, itemIndex) in block.items" :key="itemIndex">
            <component :is="part.bold ? 'strong' : 'span'" v-for="(part, index) in item" :key="index"><button v-if="part.citation" type="button" class="inline-citation" :title="part.citation.title" :aria-label="'查看引用 ' + part.citation.index + '：' + part.citation.title" @click="selectCitation(part.citation.index)">{{ part.text }}</button><template v-else>{{ part.text }}</template></component>
          </li>
        </component>
        <div v-else-if="block.type === 'table'" class="answer-table-wrapper" role="region" aria-label="回答对比表格" tabindex="0">
          <table>
            <thead><tr><th v-for="(cell, cellIndex) in block.headers" :key="cellIndex" scope="col">
              <component :is="part.bold ? 'strong' : 'span'" v-for="(part, index) in cell" :key="index"><button v-if="part.citation" type="button" class="inline-citation" :title="part.citation.title" :aria-label="'查看引用 ' + part.citation.index + '：' + part.citation.title" @click="selectCitation(part.citation.index)">{{ part.text }}</button><template v-else>{{ part.text }}</template></component>
            </th></tr></thead>
            <tbody><tr v-for="(row, rowIndex) in block.rows" :key="rowIndex"><td v-for="(cell, cellIndex) in row" :key="cellIndex">
              <component :is="part.bold ? 'strong' : 'span'" v-for="(part, index) in cell" :key="index"><button v-if="part.citation" type="button" class="inline-citation" :title="part.citation.title" :aria-label="'查看引用 ' + part.citation.index + '：' + part.citation.title" @click="selectCitation(part.citation.index)">{{ part.text }}</button><template v-else>{{ part.text }}</template></component>
            </td></tr></tbody>
          </table>
        </div>
        <component :is="block.type === 'heading' ? (block.level === 2 ? 'h2' : 'h3') : block.type === 'quote' ? 'blockquote' : 'p'" v-else>
          <component :is="part.bold ? 'strong' : 'span'" v-for="(part, index) in block.parts" :key="index"><button v-if="part.citation" type="button" class="inline-citation" :title="part.citation.title" :aria-label="'查看引用 ' + part.citation.index + '：' + part.citation.title" @click="selectCitation(part.citation.index)">{{ part.text }}</button><template v-else>{{ part.text }}</template></component>
        </component>
      </template>
    </div>
    <section v-if="sources.length" class="answer-evidence" aria-label="引用来源">
      <button class="evidence-toggle" :aria-expanded="expanded" @click="expanded = !expanded">{{ sources.length }} 个引用来源 <span>{{ expanded ? '收起 −' : '展开 +' }}</span></button>
      <div v-show="expanded" class="evidence-grid">
        <article v-for="citation in sources" :id="'evidence-' + messageId + '-' + citation.index" :key="citation.index" tabindex="-1" class="evidence-card" :class="{ selected: selected === citation.index }">
          <div class="evidence-meta"><span>[{{ citation.index }}] {{ citation.source || '来源未标注' }}</span><span>{{ citation.origin === 'web' ? '网络检索' : '新闻库' }}</span></div>
          <a v-if="safeCitationHref(citation.url)" :href="safeCitationHref(citation.url)!" target="_blank" rel="noopener noreferrer">{{ citation.title }} ↗</a><span v-else class="evidence-title">{{ citation.title }}</span>
          <time :datetime="citation.date?.toISOString()">{{ citation.date ? dateFormatter.format(citation.date) : '发布日期未知' }}</time><span v-if="!safeCitationHref(citation.url)" class="evidence-unavailable">未提供可用链接</span>
        </article>
      </div>
      <p class="evidence-note">点击正文中的引用编号查看来源。</p>
    </section>
    <p v-else class="evidence-note">此回答未附引用来源。</p>
  </div>
</template>
<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import type { Citation } from '@/types'
import { answerBlocks, validCitations, safeCitationHref } from '@/utils/citations'
import { utcDate } from '@/utils/reading'
const props = defineProps<{ content: string; citations?: Citation[] | null; messageId: number | string }>()
const dateFormatter = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
const sources = computed(() => validCitations(props.citations || []).map(citation => ({ ...citation, date: utcDate(citation.published_at || null) })))
const blocks = computed(() => answerBlocks(props.content, sources.value))
const expanded = ref(true), selected = ref<number | null>(null)
async function selectCitation(index: number) {
  expanded.value = true; selected.value = index
  await nextTick()
  const card = document.getElementById('evidence-' + props.messageId + '-' + index)
  card?.focus({ preventScroll: true }); card?.scrollIntoView({ block: 'nearest', behavior: 'auto' })
}
</script>
<style scoped>
.answer-text { overflow-wrap:anywhere; line-height:1.95; font-size:14px; color:#d7dadd; }
.answer-text p,.answer-text li,.answer-text blockquote { white-space:pre-wrap; }
.answer-text p { margin:0 0 14px; }
.answer-text>p:first-child { color:#ece4dd; }
.answer-text h2,.answer-text h3 { color:#ebd4c4; line-height:1.6; font-weight:600; margin:22px 0 10px; }
.answer-text h2 { font-size:17px; }
.answer-text h3 { font-size:15px; }
.answer-text>:first-child { margin-top:0; }
.answer-text ul,.answer-text ol { padding-left:24px; margin:10px 0 16px; }
.answer-text ul { list-style:disc; }
.answer-text ol { list-style:decimal; }
.answer-text li { padding-left:3px; margin:6px 0; }
.answer-text blockquote { margin:14px 0; padding:8px 14px; border-left:3px solid #88664f; color:#b4bdc7; background:#191d22; }
.answer-text strong { font-weight:650; color:#ece1d9; }
.answer-table-wrapper { max-width:100%; min-width:0; overflow-x:auto; margin:14px 0; contain:inline-size; }
.answer-table-wrapper table { border-collapse:collapse; width:max-content; min-width:100%; }
.answer-table-wrapper th,.answer-table-wrapper td { min-width:120px; max-width:320px; padding:8px 12px; border:1px solid #363a40; text-align:left; vertical-align:top; white-space:pre-wrap; }
.answer-table-wrapper th { color:#ebd4c4; font-weight:600; }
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


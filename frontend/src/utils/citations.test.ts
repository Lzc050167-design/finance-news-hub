import { describe, expect, it } from 'vitest'
import { safeCitationHref, citationParts, validCitations, answerParts, answerBlocks } from './citations'
const source = { index: 1, title: 'Evidence', source: 'Official', origin: 'local', url: 'https://example.com/article' }
describe('Citation safety', () => {
  it.each(['javascript:alert(1)', 'data:text/html,<script>', '//evil.test', '/admin', 'https://u:p@example.com', 'https://example.com\\@evil.test', 'https://exa\nmple.com', 'not a url'])('blocks unsafe href %s', value => expect(safeCitationHref(value)).toBeNull())
  it('allows only http(s) or explicit local article paths', () => {
    expect(safeCitationHref('https://example.com/a?q=1')).toBe('https://example.com/a?q=1')
    expect(safeCitationHref('/news/12')).toBe('/news/12')
  })
  it('only makes tool-backed markers interactive, preserving unknown markers as text', () => {
    const parts = citationParts('<script>alert(1)</script> fact [1] and [99]', [source])
    expect(parts.filter(p => p.citation)).toHaveLength(1)
    expect(parts.map(p => p.text).join('')).toContain('<script>')
    expect(parts.find(p => p.text === '[99]')?.citation).toBeUndefined()
  })
  it('deduplicates citations and ignores invalid indices', () => expect(validCitations([source, source, { ...source, index: -1 }])).toHaveLength(1))
})

describe('limited answer Markdown', () => {
  it('groups paragraphs, headings, lists and quotations without HTML output', () => {
    const blocks = answerBlocks('先给结论。\r\n补充。\r\n\r\n## 事实\n- 第一条 [1]\n* 第二条\n### 分析\n3. 第三条\n4) 第四条\n> 原文\n> 续文', [source])
    expect(blocks.map(block => block.type)).toEqual(['paragraph', 'heading', 'list', 'heading', 'list', 'quote'])
    expect(blocks[0]).toMatchObject({ parts: [{ text: '先给结论。\n补充。' }] })
    expect(blocks[1]).toMatchObject({ level: 2 })
    expect(blocks[2]).toMatchObject({ ordered: false, items: [[{ text: '第一条 ' }, { citation: source }], [{ text: '第二条' }]] })
    expect(blocks[3]).toMatchObject({ level: 3 })
    expect(blocks[4]).toMatchObject({ ordered: true, start: 3 })
    expect(blocks[5]).toMatchObject({ parts: [{ text: '原文\n续文' }] })
  })
  it('uses the same safe citation tokens inside bold text', () => {
    const parts = answerParts('**重点 [1]**，未知 [99] 与 **未闭合', [source])
    expect(parts.find(part => part.citation)).toEqual({ text: '[1]', citation: source, bold: true })
    expect(parts.filter(part => part.citation)).toHaveLength(1)
    expect(parts.map(part => part.text).join('')).toBe('重点 [1]，未知 [99] 与 **未闭合')
  })
  it('keeps unsupported headings, HTML, images and links as plain text', () => {
    const text = '# 原始标题\n#### 原始子标题\n<script>alert(1)</script> [链接](javascript:alert(1)) ![图片](https://example.com/a.png)'
    const blocks = answerBlocks(text)
    expect(blocks).toEqual([{ type: 'paragraph', parts: [{ text, citation: undefined, bold: false }] }])
  })
  it('preserves the original background, conclusion and subsection order', () => {
    const blocks = answerBlocks('## 背景\n事实 [1]\n## **结论**\n结论段。\n### 影响\n影响段。\n## 不确定性\n待核对。', [source])
    expect(blocks.filter(block => block.type === 'heading').map(block => block.parts.map(part => part.text).join(''))).toEqual(['背景', '结论', '影响', '不确定性'])
    expect(blocks[1]).toMatchObject({ parts: [{ text: '事实 ' }, { citation: source }] })
    expect(blocks[3]).toMatchObject({ parts: [{ text: '结论段。' }] })
    expect(blocks[5]).toMatchObject({ parts: [{ text: '影响段。' }] })
  })
  it.each([
    '| 方案 | **费用 [1]** |\n| :--- | ---: |\n| A | 10 [99] |\n| B | |',
    '方案 | **费用 [1]**\n:--- | ---:\nA | 10 [99]\n| B | |',
  ])('parses pipe tables with safe inline cells and preserves surrounding order: %s', text => {
    const blocks = answerBlocks('背景。\n' + text + '\n## 结论\n按需选择。', [source])
    expect(blocks.map(block => block.type)).toEqual(['paragraph', 'table', 'heading', 'paragraph'])
    expect(blocks[1]).toMatchObject({
      type: 'table',
      headers: [[{ text: '方案' }], [{ text: '费用 ', bold: true }, { text: '[1]', citation: source, bold: true }]],
      rows: [[[{ text: 'A' }], [{ text: '10 ' }, { text: '[99]', citation: undefined }]], [[{ text: 'B' }], []]],
    })
  })
  it('handles escaped pipes and backslashes without introducing extra cells', () => {
    const blocks = answerBlocks(String.raw`| 方案 | 描述 |
| --- | --- |
| A \| B | C:\\tmp |
| C | 末尾 \|`)
    expect(blocks[0]).toMatchObject({ type: 'table', rows: [
      [[{ text: 'A | B' }], [{ text: 'C:\\tmp' }]],
      [[{ text: 'C' }], [{ text: '末尾 |' }]],
    ] })
  })
  it.each([
    '| A | B |\n| 1 | 2 |',
    '| A | B |\n| C | D |\n| --- | --- |\n| 1 | 2 |',
    '| A | B | C |\n| --- | --- |\n| --- | --- |\n| 1 | 2 |',
    '| A | B |\n| -- | --- |\n| 1 | 2 |',
    '| A | B |\n| ---x | --- |\n| 1 | 2 |',
    '| A | B |\n| - - - | --- |\n| 1 | 2 |',
    '| A | B |\n| :::--- | --- |\n| 1 | 2 |',
    '| A | B |\n| --- |\n| 1 | 2 |',
    '| A | B |\n| --- | --- | --- |\n| 1 | 2 |',
    '| A | B |\n| --- | --- |\n| 1 |',
    '| A | B |\n| --- | --- |\n| 1 | 2 | 3 |',
    '| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 |',
    '| A | B |\n| --- | --- |',
    '| A | B |\n| --- | --- |\nnot a pipe row',
    '| A | |\n| --- | --- |\n| 1 | 2 |',
    '| A |\n| --- |\n| 1 |',
  ])('keeps malformed or unsupported tables intact as text: %s', text => {
    expect(answerBlocks(text)).toEqual([{ type: 'paragraph', parts: [{ text, bold: false }] }])
  })
  it('ends tables at blank lines, prose or existing semantic blocks', () => {
    const text = '| A | B |\n| --- | --- |\n| 1 | 2 |'
    expect(answerBlocks(text + '\n\n| not a table |').map(block => block.type)).toEqual(['table', 'paragraph'])
    expect(answerBlocks(text + '\n正文\n> 引文 | 原样\n- 列表 | 原样').map(block => block.type)).toEqual(['table', 'paragraph', 'quote', 'list'])
  })
  it('does not infer a conclusion or add a disclaimer to unlabelled content', () => {
    expect(answerBlocks('原始回答\n\n第二段')).toEqual([
      { type: 'paragraph', parts: [{ text: '原始回答', bold: false }] },
      { type: 'paragraph', parts: [{ text: '第二段', bold: false }] },
    ])
    expect(answerBlocks(' \n\n')).toEqual([])
  })
  it('separates adjacent ordered and unordered lists', () => {
    expect(answerBlocks('- 项目\n1. 步骤').map(block => block.type === 'list' && block.ordered)).toEqual([false, true])
  })
})


// Markdown 文档解析：按标题切成一条条知识，并把 Markdown 渲染为安全 HTML
import { marked } from 'marked'
import DOMPurify from 'dompurify'

function findHeadings(lines) {
  const headings = []
  let inFence = false
  lines.forEach((line, i) => {
    if (/^\s*(```|~~~)/.test(line)) {
      inFence = !inFence
      return
    }
    if (inFence) return
    const m = /^(#{1,6})\s+(.*\S)\s*$/.exec(line)
    if (m) headings.push({ level: m[1].length, text: m[2].replace(/\s+#+\s*$/, '').trim(), line: i })
  })
  return headings
}

/**
 * 解析文档为知识条目：
 *  - 按 `##` / `###` 拆分，每个叶子标题（后面没有更小标题）算一条；
 *  - `##` 标题下直接有内容（没有紧跟 `###`）时，这一章本身也算一条；
 *  - 没有任何 `##`/`###` 时退回按 `#` 标题拆分，再没有就整篇算一条。
 * 返回 [{ chapter, title, body }]
 */
export function parseKnowledge(md, fallbackTitle = '未命名文档') {
  const lines = String(md || '').replace(/\r\n?/g, '\n').split('\n')
  const headings = findHeadings(lines)

  let split = headings.filter((h) => h.level === 2 || h.level === 3)
  if (!split.length) split = headings.filter((h) => h.level === 1 || h.level === 2 || h.level === 3)
  if (!split.length) {
    const body = lines.join('\n').trim()
    return body ? [{ chapter: '', title: fallbackTitle, body }] : []
  }

  const entries = []
  let chapter = ''
  for (let k = 0; k < split.length; k += 1) {
    const h = split[k]
    const endLine = k + 1 < split.length ? split[k + 1].line : lines.length
    const body = lines.slice(h.line + 1, endLine).join('\n').trim()
    if (h.level <= 2) {
      chapter = h.text
      if (body) entries.push({ chapter: h.text, title: h.text, body })
    } else {
      entries.push({ chapter, title: h.text, body })
    }
  }
  return entries
}

export function renderMarkdown(md) {
  const html = marked.parse(String(md || ''), { gfm: true, breaks: false, async: false })
  return DOMPurify.sanitize(html)
}

export function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import logo from '../assets/pet.png'
import { escapeHtml, parseKnowledge, renderMarkdown } from '../lib/mdParser.js'
import { knowledgeAPI } from '../lib/petApi.js'

const docs = ref([])          // 知识库里的 md 文档列表
const docName = ref('')       // 当前文档
const entries = ref([])       // 解析出的知识条目 [{ chapter, title, body }]
const shown = ref(0)          // 已输出到第几条（只手动翻条，不自动播放）
const dirPath = ref('')
const notice = ref('')
const dragging = ref(false)
const chatEl = ref(null)
const htmlCache = new Map()

let noticeTimer = null
let dragDepth = 0

const total = computed(() => entries.value.length)
const progress = computed(() => (total.value ? Math.round((shown.value / total.value) * 100) : 0))

function setNotice(msg, ms = 2400) {
  notice.value = msg || ''
  clearTimeout(noticeTimer)
  if (msg && ms) noticeTimer = setTimeout(() => { notice.value = '' }, ms)
}

function progressKey(name) {
  return `whale-know:${name}`
}

function saveProgress() {
  if (!docName.value) return
  try {
    localStorage.setItem(progressKey(docName.value), String(shown.value))
  } catch { /* ignore */ }
}

const visible = computed(() => {
  return entries.value.slice(0, shown.value).map((e, i) => {
    if (!htmlCache.has(i)) htmlCache.set(i, renderMarkdown(e.body))
    return {
      chapter: e.chapter,
      titleHtml: escapeHtml(e.title),
      bodyHtml: htmlCache.get(i),
    }
  })
})

function scrollToBottom() {
  nextTick(() => {
    if (chatEl.value) chatEl.value.scrollTop = chatEl.value.scrollHeight
  })
}

async function refreshDocs() {
  docs.value = await knowledgeAPI.list()
}

async function loadDoc(name, preset = null) {
  if (!name) return
  const data = preset || (await knowledgeAPI.read(name))
  if (!data) {
    setNotice(`读取失败：${name}`)
    return
  }
  docName.value = data.name
  htmlCache.clear()
  entries.value = parseKnowledge(data.content, data.name.replace(/\.(md|markdown)$/i, ''))
  const saved = Number(localStorage.getItem(progressKey(data.name)) || 0)
  shown.value = Math.max(0, Math.min(entries.value.length, Number.isFinite(saved) ? saved : 0))
  scrollToBottom()
}

function onSelect(e) {
  loadDoc(e.target.value)
}

async function importFromText(name, content) {
  if (!/\.(md|markdown)$/i.test(name)) {
    setNotice('只支持 .md / .markdown 文档')
    return false
  }
  const saved = await knowledgeAPI.importText(name, content)
  if (!saved) {
    setNotice('保存失败，请检查知识库目录权限')
    return false
  }
  await refreshDocs()
  await loadDoc(saved.name, saved)
  setNotice(`已保存到知识库：${saved.name}（共 ${total.value} 条知识）`, 3000)
  return true
}

async function pickFile() {
  const picked = await knowledgeAPI.pick()
  if (!picked) return
  await importFromText(picked.name, picked.content)
}

async function onDrop(e) {
  dragging.value = false
  dragDepth = 0
  const files = Array.from(e.dataTransfer?.files || [])
  for (const f of files) {
    if (!/\.(md|markdown)$/i.test(f.name)) {
      setNotice(`已忽略非 Markdown 文件：${f.name}`)
      continue
    }
    const text = await f.text()
    await importFromText(f.name, text)
  }
}

// 拖拽经过子元素时也会触发 dragleave，用计数避免提示闪烁
function onDragEnter() {
  dragDepth += 1
  dragging.value = true
}

function onDragLeave() {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragging.value = false
}

async function removeDoc() {
  if (!docName.value) return
  if (!window.confirm(`确定从知识库删除《${docName.value}》吗？`)) return
  const name = docName.value
  await knowledgeAPI.remove(name)
  try { localStorage.removeItem(progressKey(name)) } catch { /* ignore */ }
  await refreshDocs()
  if (docs.value.length) {
    await loadDoc(docs.value[0].name)
  } else {
    docName.value = ''
    entries.value = []
    shown.value = 0
    htmlCache.clear()
  }
}

function openDir() {
  knowledgeAPI.openDir()
}

// ---------------- 逐条输出（仅手动，不自动播放）
function next() {
  if (shown.value < total.value) {
    shown.value += 1
    saveProgress()
    scrollToBottom()
  }
}

function prev() {
  if (shown.value > 0) {
    shown.value -= 1
    saveProgress()
    scrollToBottom()
  }
}

function restart() {
  shown.value = 0
  saveProgress()
  scrollToBottom()
}

onMounted(async () => {
  dirPath.value = await knowledgeAPI.dir()
  await refreshDocs()
  if (docs.value.length) await loadDoc(docs.value[0].name)
})
</script>

<template>
  <section
    class="kg"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent
    @dragleave.prevent="onDragLeave"
    @drop.prevent="onDrop"
  >
    <div class="kg-toolbar">
      <select class="doc-select" :value="docName" :disabled="!docs.length" @change="onSelect">
        <option v-if="!docs.length" value="">暂无文档</option>
        <option v-for="d in docs" :key="d.name" :value="d.name">{{ d.name }}</option>
      </select>
      <button class="btn small primary" @click="pickFile">上传 md</button>
      <button class="btn small" title="打开知识库文件夹" @click="openDir">📂</button>
      <button class="btn small danger" :disabled="!docName" title="删除当前文档" @click="removeDoc">删除</button>
    </div>

    <div ref="chatEl" class="kg-chat">
      <div v-if="!docName" class="msg bot">
        <img class="avatar" :src="logo" alt="" />
        <div class="bubble">
          <p>还没有知识文档～</p>
          <p>点击上方「上传 md」或把 <code>.md</code> 文件拖到这里，我会把它保存到知识库目录，然后一条一条输出给你。</p>
          <p class="hint">知识库目录：<code>{{ dirPath || '知识库' }}</code></p>
        </div>
      </div>

      <template v-else>
        <div class="msg user">
          <div class="user-bubble">载入《{{ docName }}》，共 {{ total }} 条知识</div>
        </div>
        <div class="msg bot">
          <img class="avatar" :src="logo" alt="" />
          <div class="bubble">
            <p>好呀～点击下面的「下一条」，我一条一条讲给你听。</p>
          </div>
        </div>

        <div v-for="(e, i) in visible" :key="i" class="msg bot">
          <img class="avatar" :src="logo" alt="" />
          <div class="bubble knowledge">
            <div class="k-meta">
              <span class="k-no">第 {{ i + 1 }} / {{ total }} 条</span>
              <span v-if="e.chapter" class="k-chapter">{{ e.chapter }}</span>
            </div>
            <h3 class="k-title" v-html="e.titleHtml"></h3>
            <div class="md" v-html="e.bodyHtml"></div>
          </div>
        </div>

        <div v-if="total > 0 && shown === total" class="msg bot">
          <img class="avatar" :src="logo" alt="" />
          <div class="bubble">
            <p>🎉 《{{ docName }}》的 {{ total }} 条知识全部输出完啦！可以换一份文档，或点「从头」再复习一遍。</p>
          </div>
        </div>
      </template>
    </div>

    <div v-if="notice" class="kg-notice">{{ notice }}</div>

    <div class="kg-controls">
      <button class="btn small" :disabled="shown <= 0" @click="prev">◀ 上一条</button>
      <div class="kg-progress">
        <span>{{ shown }} / {{ total }}</span>
        <div class="progress-bar"><div class="progress-fill" :style="{ width: progress + '%' }"></div></div>
      </div>
      <button class="btn small primary" :disabled="shown >= total" @click="next">下一条 ▶</button>
      <button class="btn small" :disabled="shown <= 0" @click="restart">从头</button>
    </div>

    <div v-if="dragging" class="kg-drop">松开鼠标，把 md 文档保存到知识库</div>
  </section>
</template>

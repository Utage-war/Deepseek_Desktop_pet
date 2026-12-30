<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import MenuPanel from './components/MenuPanel.vue'
import KnowledgeDialog from './components/KnowledgeDialog.vue'
import AiChat from './components/AiChat.vue'
import { petCmd, petStatus, ui } from './lib/petApi.js'
import logo from './assets/pet.png'

const tab = ref('control')
const status = ref({ online: false })
const notice = ref('')
let pollTimer = null
let noticeTimer = null

const SIZES = {
  control: { w: 360, h: 620 },
  knowledge: { w: 380, h: 720 },
  ai: { w: 380, h: 720 },
}

function flash(msg) {
  notice.value = msg
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 2200)
}

async function refresh() {
  const res = await petStatus()
  status.value = res && res.ok ? { ...res, online: true } : { online: false, error: res?.error || 'offline' }
}

async function sendCmd(cmd) {
  const res = await petCmd(cmd)
  if (!res || !res.ok) {
    flash(res?.error === 'offline' ? '桌宠未运行，请先启动桌宠' : `操作失败：${res?.error || '未知错误'}`)
    return
  }
  setTimeout(refresh, 120)
}

function hide() {
  ui.hide()
}

// 标题栏拖动：优先交给 Qt 的系统级移动（startSystemMove），失败时用 JS 增量移动兜底
async function onTitleMouseDown(e) {
  if (e.button !== 0) return
  if (e.target.closest('button, input, select, a')) return
  e.preventDefault()
  const ok = await ui.startDrag()
  if (ok) return
  let lastX = e.screenX
  let lastY = e.screenY
  const onMove = (ev) => {
    const dx = ev.screenX - lastX
    const dy = ev.screenY - lastY
    lastX = ev.screenX
    lastY = ev.screenY
    if (dx || dy) ui.moveBy(dx, dy)
  }
  const onUp = () => {
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

function applySize() {
  const s = SIZES[tab.value] || SIZES.control
  ui.setSize(s.w, s.h)
}

watch(tab, applySize)

onMounted(() => {
  applySize()
  refresh()
  pollTimer = setInterval(refresh, 1000)
  ui.onShown(() => {
    applySize()
    refresh()
  })
})

onBeforeUnmount(() => {
  clearInterval(pollTimer)
  clearTimeout(noticeTimer)
})
</script>

<template>
  <div class="shell">
    <header class="titlebar" @mousedown="onTitleMouseDown">
      <div class="brand">
        <img class="brand-logo" :src="logo" alt="" />
        <span class="brand-name">鲸鱼菜单</span>
        <span class="brand-sub">女仆桌宠控制台</span>
      </div>
      <button class="icon-btn" title="收起" @click="hide">✕</button>
    </header>

    <nav class="tabs">
      <button :class="['tab', { active: tab === 'control' }]" @click="tab = 'control'">控制</button>
      <button :class="['tab', { active: tab === 'knowledge' }]" @click="tab = 'knowledge'">知识库</button>
      <button :class="['tab', { active: tab === 'ai' }]" @click="tab = 'ai'">AI 对话</button>
    </nav>

    <main class="content">
      <MenuPanel v-show="tab === 'control'" :status="status" @cmd="sendCmd" />
      <KnowledgeDialog v-show="tab === 'knowledge'" />
      <AiChat v-show="tab === 'ai'" />
    </main>

    <transition name="fade">
      <div v-if="notice" class="toast">{{ notice }}</div>
    </transition>
  </div>
</template>

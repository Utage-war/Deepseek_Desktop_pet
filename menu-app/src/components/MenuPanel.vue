<script setup>
import { computed, reactive, ref, watch } from 'vue'

const props = defineProps({
  status: { type: Object, required: true },
})
const emit = defineEmits(['cmd'])

const DEFAULT_ACTIONS = [
  { id: 'happy', name: '开心' },
  { id: 'wave', name: '招手' },
  { id: 'curious', name: '歪头好奇' },
  { id: 'shy', name: '害羞' },
  { id: 'stretch', name: '伸懒腰' },
  { id: 'doze', name: '打瞌睡' },
  { id: 'wag', name: '摇尾巴' },
  { id: 'dance', name: '转圈舞' },
  { id: 'dizzy', name: '懵圈' },
]

const online = computed(() => !!props.status.online)
const actions = computed(() =>
  props.status.actions && props.status.actions.length ? props.status.actions : DEFAULT_ACTIONS,
)

const stateText = computed(() => {
  const s = props.status
  if (!s.online) return '桌宠未运行'
  if (s.hidden) return '已隐藏到托盘'
  switch (s.state) {
    case 'IDLE': return '发呆中'
    case 'TURNING': return '转身中'
    case 'WALK_LEFT':
    case 'WALK_RIGHT': return '散步中'
    case 'SLEEP': return '打瞌睡'
    case 'ACTION': return `动作：${s.action || '播放中'}`
    case 'DRAGGED': return '被拎起来了'
    case 'FALLING': return '下落中'
    case 'LANDING': return '落地回弹'
    default: return s.state || '未知状态'
  }
})

const stateClass = computed(() => {
  const s = props.status
  if (!s.online) return 'off'
  if (s.hidden) return 'hidden'
  if (s.state === 'SLEEP') return 'sleep'
  if (s.state === 'ACTION') return 'action'
  if (s.state === 'WALK_LEFT' || s.state === 'WALK_RIGHT') return 'walk'
  return 'idle'
})

// ---------------- 表情间隔设置
const editing = reactive({ min: false, max: false })
const intervalMin = ref(30)
const intervalMax = ref(60)
const settingMsg = ref('')

watch(
  () => props.status.sticker_interval,
  (iv) => {
    if (!Array.isArray(iv) || iv.length !== 2) return
    if (!editing.min) intervalMin.value = Math.round(iv[0])
    if (!editing.max) intervalMax.value = Math.round(iv[1])
  },
  { immediate: true },
)

function applyInterval() {
  let lo = Number(intervalMin.value)
  let hi = Number(intervalMax.value)
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    settingMsg.value = '请输入数字'
    return
  }
  lo = Math.max(1, Math.min(600, Math.round(lo)))
  hi = Math.max(1, Math.min(600, Math.round(hi)))
  if (lo > hi) [lo, hi] = [hi, lo]
  intervalMin.value = lo
  intervalMax.value = hi
  emit('cmd', { cmd: 'set', key: 'STICKER_INTERVAL', value: [lo, hi] })
  settingMsg.value = `已应用：每 ${lo}~${hi} 秒随机 1 次`
  setTimeout(() => { settingMsg.value = '' }, 2200)
}

function quitPet() {
  if (window.confirm('确定退出桌宠吗？')) emit('cmd', { cmd: 'quit' })
}
</script>

<template>
  <section class="panel">
    <div :class="['status-card', stateClass]">
      <span class="dot"></span>
      <div class="status-main">
        <div class="status-label">当前状态</div>
        <div class="status-text">{{ stateText }}</div>
      </div>
      <div v-if="online" class="status-side">
        <div>表情 {{ status.sticker_user }} / {{ status.sticker_builtin }}</div>
        <div>间隔 {{ Math.round(status.sticker_interval?.[0] ?? 0) }}~{{ Math.round(status.sticker_interval?.[1] ?? 0) }}s</div>
      </div>
    </div>

    <div class="section-title">动作</div>
    <div class="action-grid">
      <button
        v-for="a in actions"
        :key="a.id"
        class="btn action-btn"
        :disabled="!online || status.hidden"
        @click="emit('cmd', { cmd: 'action', id: a.id })"
      >{{ a.name }}</button>
    </div>

    <div class="section-title">行为</div>
    <div class="row-grid">
      <button class="btn" :disabled="!online || status.hidden" @click="emit('cmd', { cmd: 'walk' })">散步</button>
      <button class="btn" :disabled="!online || status.hidden" @click="emit('cmd', { cmd: 'sleep' })">睡觉</button>
      <button class="btn" :disabled="!online || status.hidden" @click="emit('cmd', { cmd: 'sticker' })">发表情</button>
      <button
        v-if="!status.hidden"
        class="btn"
        :disabled="!online"
        @click="emit('cmd', { cmd: 'hide' })"
      >隐藏到托盘</button>
      <button
        v-else
        class="btn primary"
        :disabled="!online"
        @click="emit('cmd', { cmd: 'show' })"
      >从托盘显示</button>
    </div>

    <div class="section-title">设置 · 表情包随机间隔</div>
    <div class="setting-card">
      <div class="setting-row">
        <label class="field">
          <span>最小</span>
          <input
            v-model.number="intervalMin"
            type="number"
            min="1"
            max="600"
            @focus="editing.min = true"
            @blur="editing.min = false"
          />
          <span class="unit">秒</span>
        </label>
        <span class="tilde">~</span>
        <label class="field">
          <span>最大</span>
          <input
            v-model.number="intervalMax"
            type="number"
            min="1"
            max="600"
            @focus="editing.max = true"
            @blur="editing.max = false"
          />
          <span class="unit">秒</span>
        </label>
        <button class="btn small primary" :disabled="!online" @click="applyInterval">应用</button>
      </div>
      <div class="setting-hint">
        {{ settingMsg || '修改后立即生效并记住，下次启动桌宠自动恢复（1~600 秒）' }}
      </div>
    </div>

    <div class="footer-row">
      <button class="btn danger" :disabled="!online" @click="quitPet">退出桌宠</button>
    </div>
  </section>
</template>

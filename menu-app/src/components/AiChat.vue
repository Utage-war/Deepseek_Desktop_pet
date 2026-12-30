<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import logo from '../assets/pet.png'
import { ai } from '../lib/petApi.js'

// API Key 只放内存（不写 localStorage / 不落盘）；面板收起时由桌宠通知清空
const apiKey = ref('')
const baseUrl = ref('https://api.deepseek.com')
const model = ref('deepseek-chat')

const messages = ref([])          // [{ role: 'user' | 'assistant', content }]
const input = ref('')
const sending = ref(false)
const errorMsg = ref('')
const chatEl = ref(null)

let streaming = false
let streamBuf = ''

const canSend = computed(() =>
  !sending.value && input.value.trim().length > 0 && apiKey.value.trim().length > 0)

function scrollToBottom() {
  nextTick(() => {
    if (chatEl.value) chatEl.value.scrollTop = chatEl.value.scrollHeight
  })
}

function onDelta(piece) {
  if (!streaming) {
    streaming = true
    streamBuf = ''
    messages.value.push({ role: 'assistant', content: '' })
  }
  streamBuf += piece
  messages.value[messages.value.length - 1].content = streamBuf
  scrollToBottom()
}

function onDone(full) {
  const text = full || streamBuf
  if (!streaming) {
    messages.value.push({ role: 'assistant', content: text })
  } else {
    messages.value[messages.value.length - 1].content = text
  }
  streaming = false
  streamBuf = ''
  sending.value = false
  scrollToBottom()
}

function onError(msg) {
  streaming = false
  streamBuf = ''
  sending.value = false
  errorMsg.value = msg || '请求失败'
}

async function send() {
  if (sending.value) return
  if (!apiKey.value.trim()) {
    errorMsg.value = '请先填写 API Key'
    return
  }
  const text = input.value.trim()
  if (!text) return
  errorMsg.value = ''
  input.value = ''
  messages.value.push({ role: 'user', content: text })
  sending.value = true
  scrollToBottom()
  const history = messages.value.map((m) => ({ role: m.role, content: m.content }))
  const res = await ai.chatStart({
    apiKey: apiKey.value.trim(),
    baseUrl: baseUrl.value.trim(),
    model: model.value.trim(),
    messages: history,
  })
  if (!res.ok) onError(res.error === 'offline' ? '桌宠未连接' : (res.error || '无法发送'))
}

function stop() {
  ai.chatCancel()
}

function clearChat() {
  if (sending.value) ai.chatCancel()
  messages.value = []
  errorMsg.value = ''
}

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

onMounted(() => {
  ai.onDelta(onDelta)
  ai.onDone(onDone)
  ai.onError(onError)
  ai.onHidden(() => {
    apiKey.value = ''           // 面板收起后需要重新输入 Key
    if (sending.value) ai.chatCancel()
  })
})
</script>

<template>
  <section class="ai">
    <div class="ai-config">
      <label class="ai-field">
        <span>API Key</span>
        <input v-model="apiKey" type="password" placeholder="sk-...（仅内存，不保存）" autocomplete="off" spellcheck="false" />
      </label>
      <div class="ai-config-row">
        <label class="ai-field">
          <span>Base URL</span>
          <input v-model="baseUrl" type="text" placeholder="https://api.deepseek.com" spellcheck="false" />
        </label>
        <label class="ai-field narrow">
          <span>模型</span>
          <input v-model="model" type="text" placeholder="deepseek-chat" spellcheck="false" />
        </label>
      </div>
      <div class="ai-tip">
        Key 只在本次打开期间有效（不落盘）；首次对话前会读取知识库「AI对话记忆.md」初始化，退出/收起前会把对话自动整理进去。
      </div>
    </div>

    <div ref="chatEl" class="ai-chat">
      <div v-if="!messages.length" class="msg bot">
        <img class="avatar" :src="logo" alt="" />
        <div class="bubble">
          <p>主人好呀～我是鲸鱼女仆，填好 API Key 就可以聊天啦。</p>
          <p>每次第一次对话前，人家会先读一遍知识库里的「AI对话记忆.md」；退出前会把聊过的内容整理进去保存～</p>
        </div>
      </div>

      <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role === 'user' ? 'user' : 'bot']">
        <template v-if="m.role === 'user'">
          <div class="user-bubble">{{ m.content }}</div>
        </template>
        <template v-else>
          <img class="avatar" :src="logo" alt="" />
          <div class="bubble">
            <div v-if="m.content" class="ai-reply">{{ m.content }}</div>
            <div v-else class="ai-typing">思考中…</div>
          </div>
        </template>
      </div>

      <div v-if="sending && (!messages.length || messages[messages.length - 1].role === 'user')" class="msg bot">
        <img class="avatar" :src="logo" alt="" />
        <div class="bubble"><div class="ai-typing">思考中…</div></div>
      </div>
    </div>

    <div v-if="errorMsg" class="kg-notice ai-error">{{ errorMsg }}</div>

    <div class="ai-input-row">
      <textarea
        v-model="input"
        class="ai-input"
        rows="2"
        placeholder="说点什么…（Enter 发送，Shift+Enter 换行）"
        @keydown="onKeydown"
      ></textarea>
      <div class="ai-buttons">
        <button v-if="!sending" class="btn small primary" :disabled="!canSend" @click="send">发送</button>
        <button v-else class="btn small danger" @click="stop">停止</button>
        <button class="btn small" :disabled="!messages.length && !sending" @click="clearChat">清空</button>
      </div>
    </div>
  </section>
</template>

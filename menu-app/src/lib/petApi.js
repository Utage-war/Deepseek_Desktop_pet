// 与桌宠内置菜单面板通信：通过 Qt QWebChannel 直接调用 Python 桥接对象（同进程，无 HTTP）。
// 纯浏览器打开构建产物时没有 qt.webChannelTransport，所有接口降级为离线空实现。

let bridge = null
let resolveReady
const ready = new Promise((resolve) => { resolveReady = resolve })
const shownListeners = []
const hiddenListeners = []
const chatDeltaListeners = []
const chatDoneListeners = []
const chatErrorListeners = []

function emit(listeners, payload) {
  listeners.forEach((fn) => {
    try { fn(payload) } catch { /* ignore */ }
  })
}

function setupChannel() {
  if (typeof qt !== 'undefined' && qt.webChannelTransport && typeof window.QWebChannel === 'function') {
    new window.QWebChannel(qt.webChannelTransport, (channel) => {
      bridge = channel.objects.menu || null
      if (bridge) {
        if (bridge.shown) bridge.shown.connect(() => emit(shownListeners))
        if (bridge.chatDelta) bridge.chatDelta.connect((s) => emit(chatDeltaListeners, s))
        if (bridge.chatDone) bridge.chatDone.connect((s) => emit(chatDoneListeners, s))
        if (bridge.chatError) bridge.chatError.connect((s) => emit(chatErrorListeners, s))
      }
      resolveReady(bridge)
    })
  } else {
    resolveReady(null)
  }
}
setupChannel()

// Python 在面板收起（隐藏）时调用：前端清空 API Key、停止生成
window.__onPanelHidden = () => emit(hiddenListeners)

// 调用 Python 侧的 @Slot；Qt 的 QWebChannel 方法以「最后一个参数是回调」的形式返回结果
async function call(method, ...args) {
  const b = await ready
  if (!b || typeof b[method] !== 'function') return undefined
  return new Promise((resolve) => {
    try {
      b[method](...args, (result) => resolve(result))
    } catch {
      resolve(undefined)
    }
  })
}

function parseMaybe(raw) {
  if (raw === undefined || raw === null || raw === '' || raw === 'null') return null
  if (typeof raw !== 'string') return raw
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

export async function petStatus() {
  const st = parseMaybe(await call('getStatus'))
  if (!st) return { ok: false, error: 'offline' }
  return st
}

export async function petCmd(cmd) {
  const b = await ready
  if (!b) return { ok: false, error: 'offline' }
  await call('sendCmd', JSON.stringify(cmd || {}))
  return { ok: true }
}

export const ui = {
  hide: () => call('hidePanel'),
  setSize: (w, h) => call('resizePanel', Math.round(w), Math.round(h)),
  startDrag: async () => {
    const ok = await call('startDrag')
    return ok === true
  },
  moveBy: (dx, dy) => call('moveBy', Math.round(dx), Math.round(dy)),
  onShown: (cb) => { shownListeners.push(cb) },
  onHidden: (cb) => { hiddenListeners.push(cb) },
}

export const knowledgeAPI = {
  dir: async () => (await call('getKnowledgeDir')) || '',
  list: async () => parseMaybe(await call('listDocs')) || [],
  pick: async () => parseMaybe(await call('pickMd')),
  importText: async (name, content) => parseMaybe(await call('importMd', String(name), String(content))),
  read: async (name) => parseMaybe(await call('readDoc', String(name))),
  remove: async (name) => !!(await call('removeDoc', String(name))),
  openDir: async () => { await call('openDir') },
}

// AI 对话（OpenAI 兼容，流式）：Key 只在内存里，随每次请求传给桌宠，不落盘
export const ai = {
  chatStart: async ({ apiKey, baseUrl, model, messages }) => {
    const b = await ready
    if (!b) return { ok: false, error: 'offline' }
    await call('chat', String(apiKey || ''), String(baseUrl || ''), String(model || ''), JSON.stringify(messages || []))
    return { ok: true }
  },
  chatCancel: () => call('cancelChat'),
  onDelta: (cb) => { chatDeltaListeners.push(cb) },
  onDone: (cb) => { chatDoneListeners.push(cb) },
  onError: (cb) => { chatErrorListeners.push(cb) },
  onHidden: (cb) => { hiddenListeners.push(cb) },
}

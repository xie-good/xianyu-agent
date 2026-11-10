<script setup>
import { ref, onMounted, onUnmounted, nextTick } from 'vue'

const chats = ref([])
const activeChatId = ref(null)
const conversation = ref(null)
const stats = ref(null)
const error = ref('')
const messagesEl = ref(null)
const loggedIn = ref(false)
const checkingSession = ref(true)
const submitting = ref(false)
const requiresToken = ref(true)
const tokenInput = ref('')
const loginError = ref('')
let sessionVersion = 0
let timer = null

// 后端启用 DASHBOARD_TOKEN 时，用 ?token=xxx 打开页面即可，令牌存在本地供后续请求复用
const TOKEN_KEY = 'dashboard_token'
const urlToken = new URLSearchParams(location.search).get('token')
if (urlToken) {
  localStorage.setItem(TOKEN_KEY, urlToken)
  // 从地址栏抹掉令牌，避免出现在浏览器历史和分享的链接里
  history.replaceState(null, '', location.pathname)
}
const accessToken = ref(localStorage.getItem(TOKEN_KEY) || '')

function logout(message = '') {
  sessionVersion++
  clearInterval(timer)
  loggedIn.value = false
  accessToken.value = ''
  tokenInput.value = ''
  localStorage.removeItem(TOKEN_KEY)
  chats.value = []
  stats.value = null
  conversation.value = null
  activeChatId.value = null
  error.value = ''
  loginError.value = message
}

async function fetchJSON(url) {
  const version = sessionVersion
  const token = accessToken.value
  const res = await fetch(url, {
    headers: token ? { 'X-Dashboard-Token': token } : {},
    cache: 'no-store',
  })
  const body = await res.json()
  // 退出或切换登录后，旧请求不再更新页面。
  if (version !== sessionVersion) throw new Error('登录状态已改变')
  if (res.status === 401) {
    const message = token ? '访问令牌无效或已失效，请重新登录' : ''
    logout(message)
    throw new Error(message || '请输入访问令牌')
  }
  if (!res.ok) throw new Error(`${res.status} ${body.detail || '请求失败'}`)
  return body
}

async function authenticate() {
  submitting.value = true
  loginError.value = ''
  try {
    const session = await fetchJSON('/api/session')
    requiresToken.value = session.requires_token
    loggedIn.value = true
    if (accessToken.value) localStorage.setItem(TOKEN_KEY, accessToken.value)
    tokenInput.value = ''
    refreshDashboard()
    clearInterval(timer)
    timer = setInterval(refreshDashboard, 10000)
  } catch (e) {
    if (e.message !== '请输入访问令牌') loginError.value = e.message
  } finally {
    checkingSession.value = false
    submitting.value = false
  }
}

async function login() {
  if (submitting.value || !tokenInput.value.trim()) return
  accessToken.value = tokenInput.value.trim()
  await authenticate()
}

function refreshDashboard() {
  if (!loggedIn.value) return
  loadChats()
  loadStats()
  if (activeChatId.value) openChat(activeChatId.value)
}

async function loadChats() {
  try {
    chats.value = await fetchJSON('/api/chats')
    error.value = ''
  } catch (e) {
    if (loggedIn.value) error.value = `加载会话列表失败：${e.message}`
  }
}

async function loadStats() {
  try {
    stats.value = await fetchJSON('/api/stats')
  } catch {
    // 概览失败不阻塞主功能
  }
}

async function openChat(chatId) {
  activeChatId.value = chatId
  try {
    conversation.value = await fetchJSON(`/api/chats/${chatId}`)
    await nextTick()
    if (messagesEl.value) messagesEl.value.scrollTop = messagesEl.value.scrollHeight
  } catch (e) {
    if (loggedIn.value) error.value = `加载对话失败：${e.message}`
  }
}

// 相对时间，超过一天直接显示日期
function relTime(iso) {
  if (!iso) return ''
  const diff = (Date.now() - new Date(iso)) / 1000
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
  return new Date(iso).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
}

function clockTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

onMounted(authenticate)
onUnmounted(() => {
  sessionVersion++
  clearInterval(timer)
})
</script>

<template>
  <main v-if="!loggedIn" class="login-page">
    <section class="login-card" aria-labelledby="login-title">
      <div class="login-mark" aria-hidden="true">鱼</div>
      <h1 id="login-title">登录客服工作台</h1>
      <p class="login-description">连接你的闲鱼客服，查看会话与消息。</p>
      <p v-if="checkingSession" role="status">正在检查登录状态…</p>
      <form v-else @submit.prevent="login">
        <label for="dashboard-token">访问令牌</label>
        <input
          id="dashboard-token"
          v-model="tokenInput"
          type="password"
          name="token"
          autocomplete="current-password"
          placeholder="请输入 DASHBOARD_TOKEN"
          :disabled="submitting"
          :aria-invalid="Boolean(loginError)"
          aria-describedby="login-help login-error"
          required
        >
        <p id="login-help" class="login-help">使用服务端配置的 DASHBOARD_TOKEN，不是闲鱼账号密码。</p>
        <p id="login-error" class="login-error" role="alert">{{ loginError }}</p>
        <button class="login-submit" type="submit" :disabled="submitting || !tokenInput.trim()">
          {{ submitting ? '正在验证…' : '登录工作台' }}
        </button>
      </form>
      <p class="login-footer">只读工作台 · 登录后查看会话记录</p>
    </section>
  </main>

  <template v-else>
  <div class="topbar">
    <h1>闲鱼客服工作台</h1>
    <div class="stats" v-if="stats">
      <span>会话 <b>{{ stats.total_chats }}</b></span>
      <span>消息 <b>{{ stats.total_messages }}</b></span>
      <span>商品 <b>{{ stats.total_items }}</b></span>
      <span>最后活动 <b>{{ relTime(stats.last_activity) }}</b></span>
    </div>
    <button v-if="requiresToken" class="logout-button" type="button" @click="logout()">退出登录</button>
  </div>

  <div v-if="error" class="error">{{ error }}</div>

  <div class="main">
    <aside class="sidebar">
      <div
        v-for="chat in chats"
        :key="chat.chat_id"
        class="chat-item"
        :class="{ active: chat.chat_id === activeChatId }"
        @click="openChat(chat.chat_id)"
      >
        <div class="row">
          <span class="name">{{ chat.buyer_name }}</span>
          <span class="time">{{ relTime(chat.last_time) }}</span>
        </div>
        <div class="meta">
          {{ chat.item_title || chat.item_id || '未知商品' }}
          <span class="badge" v-if="chat.bargain_count > 0">议价 {{ chat.bargain_count }}</span>
        </div>
        <div class="meta">{{ chat.msg_count }} 条消息</div>
      </div>
      <div v-if="!chats.length" class="empty" style="padding: 40px 20px">暂无会话</div>
    </aside>

    <section class="conversation">
      <template v-if="conversation">
        <div class="conv-header">
          <div class="title">
            {{ chats.find(c => c.chat_id === activeChatId)?.buyer_name || activeChatId }}
          </div>
          <div class="sub">
            会话 {{ conversation.chat_id }} ·
            {{ conversation.messages.length }} 条 ·
            议价 {{ conversation.bargain_count }} 轮
          </div>
        </div>
        <div class="messages" ref="messagesEl">
          <div v-for="(m, i) in conversation.messages" :key="i" class="msg" :class="m.role">
            <div>
              <div class="bubble">{{ m.content }}</div>
              <div class="msg-time" v-if="m.role !== 'system'">{{ clockTime(m.timestamp) }}</div>
            </div>
          </div>
        </div>
      </template>
      <div v-else class="empty">选择左侧会话查看对话</div>
    </section>
  </div>
  </template>
</template>

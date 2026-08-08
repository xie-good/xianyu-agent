<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'

const chats = ref([])
const activeChatId = ref(null)
const conversation = ref(null)
const stats = ref(null)
const error = ref('')
const messagesEl = ref(null)

// 后端启用 DASHBOARD_TOKEN 时，用 ?token=xxx 打开页面即可，令牌存在本地供后续请求复用
const TOKEN_KEY = 'dashboard_token'
const urlToken = new URLSearchParams(location.search).get('token')
if (urlToken) {
  localStorage.setItem(TOKEN_KEY, urlToken)
  // 从地址栏抹掉令牌，避免出现在浏览器历史和分享的链接里
  history.replaceState(null, '', location.pathname)
}

async function fetchJSON(url) {
  const token = localStorage.getItem(TOKEN_KEY)
  const res = await fetch(url, {
    headers: token ? { 'X-Dashboard-Token': token } : {},
  })
  if (res.status === 401) {
    localStorage.removeItem(TOKEN_KEY)
    throw new Error('未授权：请用 ?token=你的令牌 打开本页')
  }
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json()
}

async function loadChats() {
  try {
    chats.value = await fetchJSON('/api/chats')
    error.value = ''
  } catch (e) {
    error.value = `加载会话列表失败：${e.message}`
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
    error.value = `加载对话失败：${e.message}`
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

let timer = null
onMounted(() => {
  loadChats()
  loadStats()
  // 机器人在另一个进程写库，这里定时拉取新数据
  timer = setInterval(() => {
    loadChats()
    loadStats()
    if (activeChatId.value) openChat(activeChatId.value)
  }, 10000)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="topbar">
    <h1>闲鱼客服工作台</h1>
    <div class="stats" v-if="stats">
      <span>会话 <b>{{ stats.total_chats }}</b></span>
      <span>消息 <b>{{ stats.total_messages }}</b></span>
      <span>商品 <b>{{ stats.total_items }}</b></span>
      <span>最后活动 <b>{{ relTime(stats.last_activity) }}</b></span>
    </div>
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

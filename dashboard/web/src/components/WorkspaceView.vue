<script setup>
import { computed, inject, nextTick, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import ChatInbox from './ChatInbox.vue'
import ChatConversation from './ChatConversation.vue'
import ItemCatalog from './ItemCatalog.vue'
import ChatDetails from './ChatDetails.vue'
import { dashboardKey } from '../composables/useDashboard'
import { useTheme } from '../composables/useTheme'
import { clockTime, formatNumber } from '../lib/format'

const { chats, stats, items, conversation, activeChatId, requiresToken, chatsError, statsError, itemsError,
  conversationError, chatsLoading, itemsLoading, conversationLoading, refreshing, lastSynced,
  logout, openChat, closeChat, loadItems, loadConversation, refreshDashboard } = inject(dashboardKey)
const { theme, toggleTheme } = useTheme()
const view = ref('inbox')
const inbox = ref(null)
const detailsDialog = ref(null)
const activeChat = computed(() => chats.value.find(chat => chat.chat_id === activeChatId.value) || null)
const metrics = computed(() => [
  { label: '累计会话', value: stats.value?.total_chats },
  { label: '消息总量', value: stats.value?.total_messages },
  { label: '商品资料', value: stats.value?.total_items },
  { label: '买家消息', value: stats.value ? (stats.value.buyer_messages ?? 0) : undefined },
])
const connectionError = computed(() => Boolean(chatsError.value || statsError.value))
watch(view, value => { if (value === 'items') loadItems() })
function backToList() { closeChat(); nextTick(() => inbox.value?.focusSearch()) }
function keepDialogFocus(event) {
  const buttons = [...detailsDialog.value.querySelectorAll('button:not(:disabled)')]
  const first = buttons[0], last = buttons.at(-1)
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
}
</script>

<template>
  <div class="workspace" :class="{ 'mobile-conversation': view === 'inbox' && activeChatId }">
    <a class="skip-link" href="#workspace-content">跳到工作台内容</a>
    <aside class="workspace-sidebar">
      <div class="brand">
        <span class="brand-icon"><AppIcon name="chats" :size="24" /></span>
        <strong>闲鱼客服</strong>
      </div>
      <nav class="workspace-nav" aria-label="工作台导航">
        <button type="button" class="nav-item" :class="{ active: view === 'inbox' }"
          :aria-current="view === 'inbox' ? 'page' : undefined" title="会话中心" @click="view = 'inbox'">
          <AppIcon name="inbox" :size="20" /><span>会话中心</span>
        </button>
        <button type="button" class="nav-item" :class="{ active: view === 'items' }"
          :aria-current="view === 'items' ? 'page' : undefined" title="商品资料" @click="view = 'items'">
          <AppIcon name="package" :size="20" /><span>商品资料</span>
        </button>
      </nav>
    </aside>

    <main id="workspace-content" class="workspace-main" tabindex="-1">
      <header class="page-heading">
        <div class="page-title-row">
          <h1>{{ view === 'inbox' ? '会话工作台' : '商品资料库' }}</h1>
          <span v-if="view === 'items' || !activeChatId" class="readonly-badge">只读</span>
        </div>
        <div class="page-actions">
          <span id="sync-status" class="sync-status" :class="{ 'sync-error': connectionError }"
            title="页面可见时每 10 秒自动同步">
            {{ connectionError ? '同步失败' : lastSynced ? '更新于 ' + clockTime(lastSynced) : '正在加载' }}
          </span>
          <details class="compact-overview">
            <summary aria-label="查看数据概览" title="查看数据概览"><AppIcon name="info" /></summary>
            <dl class="compact-overview-grid">
              <div v-for="metric in metrics" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ formatNumber(metric.value) }}</dd></div>
            </dl>
          </details>
          <button type="button" class="secondary-button refresh-button" aria-label="刷新数据" title="刷新数据"
            aria-describedby="sync-status" :disabled="refreshing" @click="refreshDashboard">
            <AppIcon :name="refreshing ? 'sync' : 'refresh'" :class="{ spin: refreshing }" :size="18" />
            <span>{{ refreshing ? '同步中' : '刷新' }}</span>
          </button>
          <button type="button" class="icon-button header-icon" :aria-label="theme === 'light' ? '切换到深色模式' : '切换到浅色模式'"
            :title="theme === 'light' ? '切换到深色模式' : '切换到浅色模式'" @click="toggleTheme">
            <AppIcon :name="theme === 'light' ? 'moon' : 'sun'" />
          </button>
          <button v-if="requiresToken" type="button" class="icon-button header-icon logout-button" aria-label="退出登录" title="退出登录" @click="logout()">
            <AppIcon name="logout" />
          </button>
        </div>
      </header>

      <section class="stat-grid" aria-label="工作台数据概览">
        <article v-for="metric in metrics" :key="metric.label" class="stat-card">
          <span class="stat-label">{{ metric.label }}</span>
          <div class="stat-value" :class="{ 'skeleton stat-skeleton': !stats && refreshing }">
            {{ !stats && refreshing ? '' : formatNumber(metric.value) }}
          </div>
        </article>
      </section>
      <div v-if="statsError" class="inline-error stats-error" role="alert">
        <AppIcon name="warning" :size="17" /><span>概览更新失败，已有数字可能不是最新数据。</span>
        <button class="text-button" type="button" :disabled="refreshing" @click="refreshDashboard">重试</button>
      </div>

      <div class="workspace-content-wrap">
        <div v-show="view === 'inbox'" class="inbox-workspace" :class="{ 'has-selection': activeChatId, 'with-details': activeChat }">
          <ChatInbox ref="inbox" :chats="chats" :active-id="activeChatId" :loading="chatsLoading" :error="chatsError"
            @select="openChat" @retry="refreshDashboard" />
          <ChatConversation :chat="activeChat" :active-id="activeChatId" :conversation="conversation" :loading="conversationLoading"
            :error="conversationError" @back="backToList" @retry="loadConversation(activeChatId)" @details="detailsDialog.showModal()" />
          <aside v-if="activeChat" class="chat-details" aria-label="会话详情">
            <ChatDetails :chat="activeChat" :conversation="conversation" />
          </aside>
          <dialog ref="detailsDialog" class="details-dialog" aria-labelledby="details-dialog-title" @keydown.tab="keepDialogFocus" @click.self="detailsDialog.close()">
            <header class="dialog-topbar">
              <h2 id="details-dialog-title">会话详情</h2>
              <button type="button" class="icon-button" aria-label="关闭会话详情" @click="detailsDialog.close()"><AppIcon name="close" /></button>
            </header>
            <ChatDetails :chat="activeChat" :conversation="conversation" compact />
          </dialog>
        </div>
        <ItemCatalog v-if="view === 'items'" :items="items" :loading="itemsLoading" :error="itemsError" @retry="loadItems" />
      </div>
    </main>
  </div>
</template>

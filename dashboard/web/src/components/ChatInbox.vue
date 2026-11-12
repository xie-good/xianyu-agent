<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { avatarTone, filterChats, formatNumber, initials, relativeTime } from '../lib/format'

const props = defineProps({ chats: { type: Array, default: () => [] }, activeId: String, loading: Boolean, error: String })
const emit = defineEmits(['select', 'retry'])
const query = ref('')
const debouncedQuery = ref('')
const filter = ref('all')
const page = ref(1)
const list = ref(null)
const search = ref(null)
const PAGE_SIZE = 40
let debounceTimer
watch(query, value => { clearTimeout(debounceTimer); debounceTimer = setTimeout(() => { debouncedQuery.value = value }, 160) })
onUnmounted(() => clearTimeout(debounceTimer))
const filtered = computed(() => filterChats(props.chats, debouncedQuery.value, filter.value))
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
const visibleChats = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
const bargainCount = computed(() => props.chats.filter(chat => chat.bargain_count > 0).length)
watch([debouncedQuery, filter], () => { page.value = 1; nextTick(() => { if (list.value) list.value.scrollTop = 0 }) })
watch(pageCount, value => { page.value = Math.min(page.value, value) })
watch(page, () => nextTick(() => { if (list.value) list.value.scrollTop = 0 }))
function reset() { query.value = ''; debouncedQuery.value = ''; filter.value = 'all'; search.value?.focus() }
defineExpose({ focusSearch: () => search.value?.focus() })
</script>

<template>
  <section class="inbox-panel" aria-labelledby="inbox-title">
    <div class="inbox-toolbar"><h2 id="inbox-title" class="sr-only">会话列表</h2><div class="search-field"><AppIcon name="search" :size="18" /><input ref="search" v-model="query" aria-label="搜索会话" placeholder="搜索会话" title="搜索买家、商品或会话 ID" type="search" autocomplete="off"><button v-if="query" class="icon-button clear-search" type="button" aria-label="清空会话搜索" @click="reset"><AppIcon name="close" :size="16" /></button></div><div class="inbox-filters" aria-label="会话筛选"><button type="button" :class="{ selected: filter === 'all' }" :aria-pressed="filter === 'all'" @click="filter = 'all'">全部会话 <span>{{ chats.length }}</span></button><button type="button" :class="{ selected: filter === 'bargain' }" :aria-pressed="filter === 'bargain'" @click="filter = 'bargain'">有议价 <span>{{ bargainCount }}</span></button></div></div>
    <div v-if="error && chats.length" class="inline-error" role="alert"><AppIcon name="warning" :size="17" /><span>更新失败，当前为上次记录。</span><button type="button" class="text-button" @click="emit('retry')">重试</button></div>
    <div ref="list" class="chat-list" :aria-busy="loading">
      <div v-if="loading && !chats.length" class="list-skeletons" role="status" aria-label="正在加载会话"><div v-for="n in 6" :key="n" class="chat-skeleton"><span class="skeleton skeleton-avatar" /><span><i class="skeleton skeleton-line" /><i class="skeleton skeleton-line short" /></span></div></div>
      <div v-else-if="error && !chats.length" class="compact-state"><span class="state-icon warning"><AppIcon name="warning" :size="28" /></span><h3>暂时无法加载会话</h3><p>{{ error }}</p><button type="button" class="secondary-button" @click="emit('retry')"><AppIcon name="refresh" :size="17" /> 重新加载</button></div>
      <div v-else-if="!filtered.length" class="compact-state"><span class="state-icon"><AppIcon :name="query || filter !== 'all' ? 'search' : 'inbox'" :size="28" /></span><h3>{{ query || filter !== 'all' ? '没有找到匹配的会话' : '暂无会话' }}</h3><button v-if="query || filter !== 'all'" type="button" class="text-button" @click="reset">清除筛选</button></div>
      <template v-else><button v-for="chat in visibleChats" :key="chat.chat_id" type="button" class="chat-row" :class="{ active: activeId === chat.chat_id }" :aria-pressed="activeId === chat.chat_id" @click="emit('select', chat.chat_id)"><span class="avatar" :class="'avatar-' + avatarTone(chat.buyer_name)">{{ initials(chat.buyer_name) }}</span><span class="chat-row-content"><span class="chat-row-heading"><strong>{{ chat.buyer_name || '未知买家' }}</strong><time>{{ relativeTime(chat.last_time) }}</time></span><span class="chat-row-product">{{ chat.item_title || chat.item_id || '商品信息未记录' }}</span><span class="chat-row-meta"><span>{{ formatNumber(chat.msg_count) }} 条消息</span><span v-if="chat.bargain_count > 0" class="bargain-badge">议价 {{ chat.bargain_count }} 轮</span></span></span></button></template>
    </div>
    <footer class="list-pagination"><span>{{ filtered.length ? ((page - 1) * PAGE_SIZE + 1) + '–' + Math.min(page * PAGE_SIZE, filtered.length) : '0' }} / {{ formatNumber(filtered.length) }} 条会话</span><div><button type="button" class="icon-button" aria-label="上一页会话" :disabled="page <= 1" @click="page--"><AppIcon name="chevronLeft" :size="16" /></button><button type="button" class="icon-button" aria-label="下一页会话" :disabled="page >= pageCount" @click="page++"><AppIcon name="chevronRight" :size="16" /></button></div></footer>
  </section>
</template>

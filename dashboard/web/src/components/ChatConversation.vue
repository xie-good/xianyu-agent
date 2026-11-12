<script setup>
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { avatarTone, clockTime, dayLabel, formatNumber, initials } from '../lib/format'
const props = defineProps({ chat: Object, activeId: String, conversation: Object, loading: Boolean, error: String })
const emit = defineEmits(['back', 'retry', 'details'])
const viewport = ref(null)
const heading = ref(null)
const historyEnd = ref(null)
const nearBottom = ref(true)
const newMessages = ref(false)
// Keep a stable reading snapshot while the backend rotates its bounded history.
const messages = shallowRef([])
const end = computed(() => Math.min(historyEnd.value ?? messages.value.length, messages.value.length))
const start = computed(() => Math.max(0, end.value - 100))
const visibleMessages = computed(() => messages.value.slice(start.value, end.value).map((message, index, visible) => ({
  ...message, index: start.value + index,
  showDate: index === 0 || dayLabel(message.timestamp) !== dayLabel(visible[index - 1].timestamp),
})))
function scrollToLatest() { nextTick(() => { if (viewport.value) viewport.value.scrollTop = viewport.value.scrollHeight; nearBottom.value = true }) }
function latest() { messages.value = props.conversation?.messages || []; historyEnd.value = null; newMessages.value = false; scrollToLatest() }
function earlier() { historyEnd.value = start.value; scrollToLatest() }
function newer() { historyEnd.value = end.value + 100 >= messages.value.length ? null : end.value + 100; scrollToLatest() }
function trackScroll() { if (viewport.value) nearBottom.value = viewport.value.scrollHeight - viewport.value.scrollTop - viewport.value.clientHeight < 100 }
function identity(message) { return message ? JSON.stringify([message.id, message.role, message.timestamp, message.content, message.user_id]) : '' }
function changed(next, previous) { return next.length !== previous.length || identity(next.at(-1)) !== identity(previous.at(-1)) || identity(next[0]) !== identity(previous[0]) }
watch(() => props.activeId, () => { messages.value = []; historyEnd.value = null; nearBottom.value = true; newMessages.value = false; nextTick(() => heading.value?.focus({ preventScroll: true })) })
watch(() => props.conversation, data => {
  if (!data) return
  const incoming = data.messages
  if (!changed(incoming, messages.value)) return
  if (!messages.value.length || (nearBottom.value && historyEnd.value === null && !newMessages.value)) {
    messages.value = incoming
    newMessages.value = false
    scrollToLatest()
  } else newMessages.value = true
}, { immediate: true })
</script>

<template>
  <section class="conversation-panel" aria-label="会话记录">
    <header v-if="activeId" class="conversation-header">
      <button type="button" class="icon-button mobile-back" aria-label="返回会话列表" @click="emit('back')"><AppIcon name="arrowLeft" /></button>
      <span class="avatar" :class="'avatar-' + avatarTone(chat?.buyer_name)">{{ initials(chat?.buyer_name) }}</span>
      <div class="conversation-person"><h2 ref="heading" tabindex="-1">{{ chat?.buyer_name || activeId }}</h2><p>{{ chat?.item_title || chat?.item_id || '商品信息未记录' }}</p></div>
      <span class="subtle-badge"><AppIcon name="lock" :size="13" /> 只读</span>
      <button class="icon-button details-trigger" type="button" aria-label="打开会话详情" title="打开会话详情" aria-haspopup="dialog" @click="emit('details')"><AppIcon name="info" /></button>
    </header>
    <template v-if="activeId">
      <div v-if="error && conversation" class="inline-error" role="alert"><AppIcon name="warning" :size="17" /><span>{{ error }}</span><button class="text-button" type="button" @click="emit('retry')">重试</button></div>
      <div v-if="loading" class="conversation-skeleton" role="status" aria-label="正在加载对话"><div v-for="n in 5" :key="n" class="skeleton skeleton-bubble" :class="{ right: n % 2 === 0 }" /></div>
      <div v-else-if="error && !conversation" class="conversation-empty"><span class="state-icon warning"><AppIcon name="warning" :size="32" /></span><h3>这段对话暂时无法打开</h3><p>{{ error }}</p><button type="button" class="secondary-button" @click="emit('retry')"><AppIcon name="refresh" :size="17" /> 重新加载</button></div>
      <template v-else-if="conversation">
        <div class="history-toolbar"><button type="button" class="text-button" :disabled="start === 0" @click="earlier"><AppIcon name="clock" :size="15" /> 更早的消息</button><span>{{ messages.length ? start + 1 : 0 }}–{{ end }} / {{ formatNumber(messages.length) }}</span><button v-if="historyEnd !== null" type="button" class="text-button" @click="newer">较新的消息 <AppIcon name="arrowRight" :size="15" /></button><span v-else-if="newMessages" class="history-current">有更新待查看</span></div>
        <div ref="viewport" class="message-scroll" tabindex="0" aria-label="聊天消息，按时间先后排列" @scroll.passive="trackScroll">
          <template v-for="message in visibleMessages" :key="activeId + '-' + message.index"><div v-if="message.showDate" class="message-date"><span>{{ dayLabel(message.timestamp) }}</span></div><div v-if="message.role === 'system'" class="system-message"><AppIcon name="info" :size="14" /><span>{{ message.content }}</span></div><div v-else class="message-row" :class="{ 'from-assistant': message.role === 'assistant' }"><span class="message-avatar" :class="message.role === 'assistant' ? 'bot-avatar' : 'avatar-' + avatarTone(chat?.buyer_name)"><AppIcon v-if="message.role === 'assistant'" name="robot" :size="19" /><template v-else>{{ initials(chat?.buyer_name) }}</template></span><div class="message-body"><div class="message-label"><span>{{ message.role === 'assistant' ? '客服助手' : chat?.buyer_name || '买家' }}</span><time>{{ clockTime(message.timestamp) }}</time></div><div class="message-bubble">{{ message.content }}</div></div></div></template>
          <div v-if="!messages.length" class="compact-state"><AppIcon name="message" :size="28" /><p>这段会话暂时没有消息。</p></div>
        </div>
        <button v-if="newMessages || historyEnd !== null" class="latest-messages-button secondary-button" type="button" @click="latest"><AppIcon name="down" :size="16" /> {{ newMessages ? '查看最新消息' : '回到最新记录' }}</button>
      </template>
    </template>
    <div v-else class="conversation-empty welcome-empty"><AppIcon name="message" :size="40" /><h3>选择会话查看消息</h3></div>
  </section>
</template>

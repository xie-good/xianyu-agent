<script setup>
import { onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { formatNumber, fullDate, relativeTime } from '../lib/format'
const props = defineProps({ chat: Object, conversation: Object, compact: Boolean })
const copyStatus = ref('')
let copyTimer
onUnmounted(() => clearTimeout(copyTimer))
watch(() => props.chat?.chat_id, () => { copyStatus.value = ''; clearTimeout(copyTimer) })
async function copyId() {
  try { await navigator.clipboard.writeText(String(props.chat.chat_id)); copyStatus.value = '会话 ID 已复制' }
  catch { copyStatus.value = '复制失败，请手动选择下方 ID' }
  clearTimeout(copyTimer)
  copyTimer = setTimeout(() => { copyStatus.value = '' }, 3500)
}
</script>

<template>
  <section class="chat-details-content">
    <div v-if="!compact" class="details-heading"><h2>会话详情</h2></div>
    <template v-if="chat">
      <div v-if="compact" class="details-person"><h3>{{ chat.buyer_name || '未知买家' }}</h3></div>
      <div class="details-block">
        <span class="details-label">关联商品</span>
        <div class="related-product"><div><strong>{{ chat.item_title || '商品标题未记录' }}</strong><span>{{ chat.item_id || 'ID 未记录' }}</span></div></div>
      </div>
      <div class="details-block">
        <dl class="conversation-facts">
          <div><dt>消息记录</dt><dd>{{ formatNumber(conversation?.messages?.length ?? chat.msg_count) }} 条</dd></div>
          <div><dt>议价轮次</dt><dd>{{ chat.bargain_count || 0 }} 轮</dd></div>
          <div><dt>最后活动</dt><dd :title="fullDate(chat.last_time)">{{ relativeTime(chat.last_time) }}</dd></div>
        </dl>
      </div>
      <div class="details-block">
        <div class="id-label"><span class="details-label">会话 ID</span><button type="button" class="icon-button" aria-label="复制会话 ID" title="复制会话 ID" @click="copyId"><AppIcon :name="copyStatus.startsWith('会话') ? 'check' : 'copy'" :size="17" /></button></div>
        <code class="chat-id">{{ chat.chat_id }}</code>
        <p class="copy-status" role="status">{{ copyStatus }}</p>
      </div>
    </template>
  </section>
</template>

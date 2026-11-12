<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { formatNumber, formatPrice, fullDate } from '../lib/format'
const props = defineProps({ items: { type: Array, default: () => [] }, loading: Boolean, error: String })
const emit = defineEmits(['retry'])
const query = ref('')
const searchText = ref('')
const page = ref(1)
const results = ref(null)
let timer
watch(query, value => { clearTimeout(timer); timer = setTimeout(() => { searchText.value = value.trim().toLocaleLowerCase(); page.value = 1 }, 160) })
onUnmounted(() => clearTimeout(timer))
const filtered = computed(() => props.items.filter(item => !searchText.value || [item.title, item.item_id, item.description].some(value => String(value || '').toLocaleLowerCase().includes(searchText.value))))
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 24)))
const visible = computed(() => filtered.value.slice((page.value - 1) * 24, page.value * 24))
watch(pages, value => { page.value = Math.min(page.value, value) })
watch([page, searchText], () => nextTick(() => { if (results.value) results.value.scrollTop = 0 }))
</script>

<template>
  <section class="catalog-panel" aria-labelledby="catalog-title">
    <header class="catalog-toolbar"><h2 id="catalog-title" class="sr-only">商品列表</h2><span class="subtle-badge" title="本地缓存，不代表实时在售库存">缓存数据</span><div class="search-field"><AppIcon name="search" :size="18" /><input v-model="query" type="search" aria-label="搜索商品" placeholder="搜索商品" title="搜索商品名称、描述或 ID"><button v-if="query" class="icon-button clear-search" type="button" aria-label="清空商品搜索" @click="query = ''"><AppIcon name="close" :size="16" /></button></div></header>
    <div v-if="error" class="inline-error" role="alert"><AppIcon name="warning" :size="18" /><span>{{ error }}</span><button class="text-button" type="button" @click="emit('retry')">重新加载</button></div>
    <div ref="results" class="catalog-scroll" role="region" aria-label="商品结果" tabindex="0" :aria-busy="loading">
      <div v-if="loading && !items.length" class="product-grid" role="status" aria-label="正在加载商品"><div v-for="n in 6" :key="n" class="product-skeleton skeleton" /></div>
      <div v-else-if="!visible.length" class="conversation-empty"><span class="state-icon"><AppIcon :name="query ? 'search' : 'package'" :size="32" /></span><h3>{{ query ? '没有找到匹配的商品' : error ? '商品资料暂时不可用' : '暂无商品资料' }}</h3><button v-if="query" class="text-button" type="button" @click="query = ''">清除搜索</button></div>
      <div v-else class="product-grid"><article v-for="item in visible" :key="item.item_id" class="product-card"><h3>{{ item.title || '未命名商品' }}</h3><p class="product-id">ID · {{ item.item_id }}</p><div class="product-price"><strong>{{ formatPrice(item.price) }}</strong></div><dl class="product-meta"><div v-if="item.sold_price !== null && item.sold_price !== undefined"><dt>记录售价</dt><dd>{{ formatPrice(item.sold_price) }}</dd></div><div v-if="item.sku_count !== undefined"><dt>规格数量</dt><dd>{{ item.sku_count }}</dd></div></dl><details v-if="item.description" class="product-description"><summary>查看商品描述</summary><p>{{ item.description }}</p></details><footer><time title="资料更新时间">{{ fullDate(item.last_updated) }}</time></footer></article></div>
    </div>
    <footer class="catalog-pagination"><span>共 {{ formatNumber(filtered.length) }} 件 · 第 {{ page }} / {{ pages }} 页</span><div><button class="secondary-button" type="button" :disabled="page <= 1" @click="page--"><AppIcon name="chevronLeft" :size="16" /> 上一页</button><button class="secondary-button" type="button" :disabled="page >= pages" @click="page++">下一页 <AppIcon name="chevronRight" :size="16" /></button></div></footer>
  </section>
</template>

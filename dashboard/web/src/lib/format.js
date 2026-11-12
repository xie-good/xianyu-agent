export function parseDate(value) {
  if (!value) return null
  const date = new Date(typeof value === 'string' ? value.replace(' ', 'T') : value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatNumber(value) {
  return value === null || value === undefined ? '—' : new Intl.NumberFormat('zh-CN').format(value)
}

export function relativeTime(value, now = Date.now()) {
  const date = parseDate(value)
  if (!date) return '暂无记录'
  const seconds = Math.max(0, (now - date.getTime()) / 1000)
  if (seconds < 60) return '刚刚'
  if (seconds < 3600) return Math.floor(seconds / 60) + ' 分钟前'
  if (seconds < 86400) return Math.floor(seconds / 3600) + ' 小时前'
  return date.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
}

export function clockTime(value) {
  const date = parseDate(value)
  return date ? date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }) : '—'
}

export function fullDate(value) {
  const date = parseDate(value)
  return date ? date.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }) : '暂无记录'
}

export function dayLabel(value) {
  const date = parseDate(value)
  return date ? date.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' }) : '时间未记录'
}

export function initials(name) {
  return Array.from(String(name || '访客').trim()).slice(0, 1).join('').toUpperCase() || '访'
}

export function avatarTone(name) {
  return Array.from(String(name || '')).reduce((sum, char) => sum + char.codePointAt(0), 0) % 4
}

export function filterChats(chats, query, filter = 'all') {
  const text = query.trim().toLocaleLowerCase()
  return chats.filter(chat => (filter !== 'bargain' || chat.bargain_count > 0) &&
    (!text || [chat.buyer_name, chat.item_title, chat.item_id, chat.chat_id].some(value => String(value || '').toLocaleLowerCase().includes(text))))
}

export function formatPrice(value) {
  if (value === null || value === undefined || value === '') return '价格未记录'
  const number = Number(value)
  return Number.isFinite(number) ? '¥ ' + new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 }).format(number) : String(value)
}

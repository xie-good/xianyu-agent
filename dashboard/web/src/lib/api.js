const invalidData = () => new Error('工作台返回了无效数据，请检查服务后重试。')
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const id = value => typeof value === 'string' || typeof value === 'number'
const count = value => Number.isInteger(value) && value >= 0

// Keep malformed responses out of reactive state, including successful HTML responses.
export function validatePayload(url, body) {
  let valid = false
  if (url === '/api/session') valid = record(body) && body.authenticated === true && typeof body.requires_token === 'boolean'
  else if (url === '/api/chats') valid = Array.isArray(body) && body.every(chat => record(chat) && id(chat.chat_id))
  else if (url === '/api/items') valid = Array.isArray(body) && body.every(item => record(item) && id(item.item_id))
  else if (url === '/api/stats') valid = record(body) && ['total_messages', 'total_chats', 'total_items'].every(key => count(body[key])) && (count(body.buyer_messages) || (body.buyer_messages === null && body.total_messages === 0))
  else if (url.startsWith('/api/chats/')) valid = record(body) && String(body.chat_id) === decodeURIComponent(url.slice('/api/chats/'.length)) && Array.isArray(body.messages) && body.messages.every(message => record(message) && typeof message.role === 'string' && (typeof message.content === 'string' || message.content === null))
  if (!valid) throw invalidData()
  return body
}

// Fetch headers cannot represent arbitrary Unicode or preserve surrounding whitespace.
export function validBrowserToken(value) {
  return /^[\x21-\x7e](?:[\x20-\x7e]*[\x21-\x7e])?$/.test(value)
}

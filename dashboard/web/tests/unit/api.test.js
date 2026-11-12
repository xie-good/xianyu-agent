import test from 'node:test'
import assert from 'node:assert/strict'
import { validatePayload, validBrowserToken } from '../../src/lib/api.js'

test('session validation requires actual successful authentication', () => {
  assert.throws(() => validatePayload('/api/session', {}), /无效数据/)
  assert.throws(() => validatePayload('/api/session', { authenticated: false, requires_token: true }))
  assert.throws(() => validatePayload('/api/session', { authenticated: true }))
  assert.equal(validatePayload('/api/session', { authenticated: true, requires_token: false }).requires_token, false)
})
test('collections reject malformed rows rather than crashing list rendering', () => {
  assert.throws(() => validatePayload('/api/chats', {}))
  assert.throws(() => validatePayload('/api/chats', [null]))
  assert.throws(() => validatePayload('/api/items', [{}]))
  assert.deepEqual(validatePayload('/api/chats', []), [])
  assert.deepEqual(validatePayload('/api/items', [{ item_id: 'one' }]), [{ item_id: 'one' }])
})
test('metrics require real counts and recognize SQLite SUM on an empty table', () => {
  const stats = { total_chats: 0, total_messages: 0, total_items: 0, buyer_messages: null }
  assert.deepEqual(validatePayload('/api/stats', stats), stats)
  assert.throws(() => validatePayload('/api/stats', {}))
  assert.throws(() => validatePayload('/api/stats', { ...stats, total_messages: 2 }))
  assert.throws(() => validatePayload('/api/stats', { ...stats, total_items: -1 }))
})
test('conversation response belongs to the requested conversation', () => {
  assert.deepEqual(validatePayload('/api/chats/a', { chat_id: 'a', messages: [] }).messages, [])
  assert.throws(() => validatePayload('/api/chats/a', { chat_id: 'b', messages: [] }))
  assert.throws(() => validatePayload('/api/chats/a', { chat_id: 'a', messages: [{}] }))
})
test('browser-compatible tokens do not silently trim or break Fetch headers', () => {
  for (const value of ['test-only-password', 'abc!@#', 'A b']) assert.equal(validBrowserToken(value), true)
  for (const value of ['', '中文密码', ' ascii', 'ascii ', 'line\nbreak', 'tab\tkey']) assert.equal(validBrowserToken(value), false)
})

import test from 'node:test'
import assert from 'node:assert/strict'
import { parseDate, relativeTime, filterChats, formatNumber, formatPrice, initials, avatarTone } from '../../src/lib/format.js'

test('dates handle SQLite timestamps, absent data, and future clock skew', () => {
  assert.ok(parseDate('2026-01-02 03:04:05'))
  assert.equal(parseDate('invalid'), null)
  assert.equal(relativeTime(null), '暂无记录')
  const now = new Date('2026-01-02T03:04:05').getTime()
  assert.equal(relativeTime('2026-01-02 03:03:05', now), '1 分钟前')
  assert.equal(relativeTime('2026-01-02 04:04:05', now), '刚刚')
})
test('zero is real data; missing numbers and prices are not fabricated', () => {
  assert.equal(formatNumber(undefined), '—')
  assert.equal(formatNumber(0), '0')
  assert.equal(formatNumber(1234), '1,234')
  assert.equal(formatPrice(null), '价格未记录')
  assert.equal(formatPrice(''), '价格未记录')
  assert.equal(formatPrice(0), '¥ 0')
  assert.equal(formatPrice('19.90'), '¥ 19.9')
})
test('conversation search matches names, titles and IDs without mutating data', () => {
  const chats = [
    { chat_id: 'A1', buyer_name: '林同学', item_title: '轻便折叠桌', item_id: 'SKU-42', bargain_count: 2 },
    { chat_id: 'B2', buyer_name: null, item_id: 'SKU-88', bargain_count: 0 },
  ]
  assert.equal(filterChats(chats, ' 林同学 ').length, 1)
  assert.equal(filterChats(chats, '折叠').length, 1)
  assert.equal(filterChats(chats, 'sku-88')[0].chat_id, 'B2')
  assert.equal(filterChats(chats, 'a1')[0].chat_id, 'A1')
  assert.equal(filterChats(chats, '', 'bargain').length, 1)
  assert.equal(filterChats(chats, 'B2', 'bargain').length, 0)
  assert.equal(chats.length, 2)
})
test('avatars are deterministic and safe for absent and Unicode names', () => {
  assert.equal(initials(''), '访')
  assert.equal(initials('林同学'), '林')
  assert.equal(initials('alex'), 'A')
  assert.equal(avatarTone('林同学'), avatarTone('林同学'))
  assert.ok(avatarTone(null) >= 0 && avatarTone(null) < 4)
})

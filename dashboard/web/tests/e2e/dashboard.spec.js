import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

const liveToken = process.env.DASHBOARD_TEST_TOKEN
const previews = path.resolve('test-results/previews')
async function capture(page, name) {
  await mkdir(previews, { recursive: true })
  await page.screenshot({ path: path.join(previews, name + '.png'), fullPage: true, animations: 'disabled' })
}
async function noHorizontalOverflow(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  const clipped = await page.evaluate(() => Array.from(document.querySelectorAll('button, input, summary')).filter(element => {
    const rect = element.getBoundingClientRect()
    return rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.top < innerHeight && (rect.left < -1 || rect.right > innerWidth + 1)
  }).map(element => element.getAttribute('aria-label') || element.textContent))
  expect(clipped).toEqual([])
}
async function accessible(page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  expect(result.violations.map(issue => ({ id: issue.id, impact: issue.impact, nodes: issue.nodes.map(node => node.target) }))).toEqual([])
}
function fixtures(count = 85) {
  const chats = Array.from({ length: count }, (_, index) => ({ chat_id: 'test-chat-' + index, buyer_name: '测试买家 ' + index, item_title: '测试商品 · 便携折叠桌 ' + index, item_id: 'item-' + index, msg_count: 245, bargain_count: index % 2 ? 0 : 2, last_time: '2026-11-11 09:12:00' }))
  const items = Array.from({ length: 25 }, (_, index) => ({ item_id: 'item-' + index, title: '测试商品 · 便携折叠桌 ' + index, description: '仅用于自动化测试的商品说明。\n这不是线上数据。', price: 99.5, sold_price: 89, sku_count: 2, last_updated: '2026-11-11 09:12:00' }))
  return { chats, items, fail: false, stats: { total_chats: count, total_messages: count * 245, total_items: 25, buyer_messages: count * 123 } }
}
async function mockApi(page, state = fixtures()) {
  await page.route('**/api/**', async route => {
    const pathname = new URL(route.request().url()).pathname
    if (pathname === '/api/session') return route.fulfill({ json: { authenticated: true, requires_token: true } })
    if (state.fail) return route.fulfill({ status: 503, json: { detail: 'test database unavailable' } })
    if (pathname === '/api/chats') return route.fulfill({ json: state.chats })
    if (pathname === '/api/stats') return route.fulfill({ json: state.stats })
    if (pathname === '/api/items') return route.fulfill({ json: state.items })
    return route.fulfill({ json: { chat_id: pathname.split('/').at(-1), bargain_count: 2, messages: Array.from({ length: 245 }, (_, index) => ({ role: index % 2 ? 'assistant' : 'user', content: '测试消息 ' + (index + 1) + (index === 244 ? '：' + 'long-unbroken-text-'.repeat(20) : '：商品资料已记录。'), timestamp: '2026-11-11 09:12:00' })) } })
  })
  return state
}
async function liveLogin(page, remember = false) {
  await page.getByLabel('工作台密码', { exact: true }).fill(liveToken)
  await page.getByLabel('在这台设备保持登录').setChecked(remember)
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '刷新数据', exact: true })).toBeEnabled()
}

test('live preview: password, real data, themes, remember login, logout', async ({ page, request }) => {
  test.skip(!liveToken, 'Set DASHBOARD_TEST_TOKEN for live authentication checks')
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
  await expect(page.getByRole('button', { name: '进入工作台' })).toBeDisabled()
  await capture(page, 'login-desktop')
  await accessible(page)
  await page.getByLabel('工作台密码', { exact: true }).fill('deliberately-wrong-password')
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.locator('#password-error')).toContainText('密码不正确')
  await page.getByRole('button', { name: '显示密码' }).click()
  await expect(page.getByLabel('工作台密码', { exact: true })).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: '隐藏密码' }).click()
  await liveLogin(page, true)
  const response = await request.get('/api/stats', { headers: { 'X-Dashboard-Token': liveToken } })
  const stats = await response.json()
  await expect(page.locator('.stat-value').nth(0)).toHaveText(new Intl.NumberFormat('zh-CN').format(stats.total_chats))
  await capture(page, 'workspace-desktop')
  await noHorizontalOverflow(page)
  await accessible(page)
  await page.getByRole('button', { name: '切换到深色模式' }).click()
  await capture(page, 'workspace-dark')
  await accessible(page)
  await page.getByRole('button', { name: '切换到浅色模式' }).click()
  if (await page.locator('.chat-row').count()) {
    await page.locator('.chat-row').first().click()
    await expect(page.locator('.message-bubble').first()).toBeVisible()
    await capture(page, 'conversation-desktop')
    await accessible(page)
  }
  await page.getByRole('button', { name: '商品资料', exact: true }).click()
  await expect(page.getByRole('heading', { name: '商品资料库' })).toBeVisible()
  await expect(page.locator('.catalog-scroll')).toHaveAttribute('aria-busy', 'false')
  await capture(page, 'catalog-desktop')
  await accessible(page)
  await page.reload()
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  expect(await page.evaluate(() => Boolean(localStorage.getItem('dashboard_token')))).toBe(true)
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
  expect(await page.evaluate(() => [localStorage.getItem('dashboard_token'), sessionStorage.getItem('dashboard_token')])).toEqual([null, null])
  await page.reload()
  await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
  expect(errors).toEqual([])
})

test('live preview: session-only storage and legacy URL token cleanup', async ({ page }) => {
  test.skip(!liveToken, 'Set DASHBOARD_TEST_TOKEN for live authentication checks')
  await page.goto('/')
  await liveLogin(page, false)
  expect(await page.evaluate(() => [Boolean(localStorage.getItem('dashboard_token')), Boolean(sessionStorage.getItem('dashboard_token'))])).toEqual([false, true])
  await page.reload()
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '退出登录' }).click()
  await page.goto('/?token=' + encodeURIComponent(liveToken) + '&view=history#saved')
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  expect(page.url()).not.toContain('token=')
  expect(page.url()).toContain('?view=history#saved')
})

test('search, negotiation filter, bounded inbox/messages, product pagination', async ({ page }) => {
  await mockApi(page)
  await page.goto('/')
  await expect(page.locator('.chat-row')).toHaveCount(40)
  await page.getByRole('button', { name: '下一页会话' }).click()
  await expect(page.locator('.chat-row').first()).toContainText('测试买家 40')
  await page.getByLabel('搜索会话').fill('测试买家 84')
  await expect(page.locator('.chat-row')).toHaveCount(1)
  await page.getByRole('button', { name: /^有议价/ }).click()
  await expect(page.locator('.chat-row')).toHaveCount(1)
  await page.getByLabel('搜索会话').fill('测试买家 83')
  await expect(page.getByRole('heading', { name: '没有找到匹配的会话' })).toBeVisible()
  await page.getByRole('button', { name: '清除筛选', exact: true }).click()
  await expect(page.locator('.chat-row')).toHaveCount(40)
  await page.locator('.chat-row').first().click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await expect(page.locator('.history-toolbar')).toContainText('146–245 / 245')
  await page.getByRole('button', { name: '更早的消息' }).click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await expect(page.locator('.history-toolbar')).toContainText('46–145 / 245')
  await page.getByRole('button', { name: '更早的消息' }).click()
  await expect(page.locator('.message-bubble')).toHaveCount(45)
  await page.getByRole('button', { name: '回到最新记录' }).click()
  await expect(page.locator('.history-toolbar')).toContainText('146–245 / 245')
  await page.getByRole('button', { name: '商品资料', exact: true }).click()
  await expect(page.locator('.product-card')).toHaveCount(24)
  await page.getByRole('button', { name: '下一页', exact: true }).click()
  await expect(page.locator('.product-card')).toHaveCount(1)
  await page.getByLabel('搜索商品').fill('便携折叠桌 3')
  await expect(page.locator('.product-card')).toHaveCount(1)
  await page.getByText('查看商品描述', { exact: true }).click()
  await expect(page.locator('.product-description p')).toBeVisible()
  await noHorizontalOverflow(page)
})

test('empty and failed APIs display honest, recoverable states', async ({ page }) => {
  const state = fixtures(0)
  state.items = []
  state.stats = { total_chats: 0, total_messages: 0, total_items: 0, buyer_messages: null }
  await mockApi(page, state)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '暂无会话' })).toBeVisible()
  await expect(page.locator('.stat-value').nth(3)).toHaveText('0')
  state.fail = true
  await page.getByRole('button', { name: '刷新数据', exact: true }).click()
  await expect(page.getByRole('heading', { name: '暂时无法加载会话' })).toBeVisible()
  await page.getByRole('button', { name: '商品资料', exact: true }).click()
  await expect(page.getByRole('heading', { name: '商品资料暂时不可用' })).toBeVisible()
  state.fail = false
  await page.getByRole('button', { name: '重新加载', exact: true }).click()
  await expect(page.getByRole('heading', { name: '暂无商品资料' })).toBeVisible()
})

test('375px and landscape layouts, dark theme, reduced motion, keyboard return', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await mockApi(page, fixtures(8))
  await page.goto('/')
  await expect(page.locator('.chat-row')).toHaveCount(8)
  await noHorizontalOverflow(page)
  await accessible(page)
  await capture(page, 'workspace-mobile')
  await page.locator('.chat-row').first().click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await expect(page.locator('.inbox-panel')).toBeHidden()
  await noHorizontalOverflow(page)
  await capture(page, 'conversation-mobile')
  await accessible(page)
  await page.getByRole('button', { name: '返回会话列表' }).click()
  await expect(page.getByLabel('搜索会话')).toBeFocused()
  await page.getByRole('button', { name: '切换到深色模式' }).click()
  await noHorizontalOverflow(page)
  await capture(page, 'workspace-mobile-dark')
  await accessible(page)
  await page.setViewportSize({ width: 812, height: 375 })
  await page.locator('.chat-row').first().click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await noHorizontalOverflow(page)
  await capture(page, 'workspace-landscape')
})

test('late conversation response cannot replace a newer selection', async ({ page }) => {
  await mockApi(page, fixtures(4))
  let release
  await page.route('**/api/chats/test-chat-0', async route => {
    await new Promise(resolve => { release = resolve })
    await route.fulfill({ json: { chat_id: 'test-chat-0', messages: [{ role: 'user', content: 'stale response', timestamp: '2026-11-11 09:12:00' }] } }).catch(() => {})
  })
  try {
    await page.goto('/')
    await page.locator('.chat-row').nth(0).click()
    await expect.poll(() => Boolean(release)).toBe(true)
    await page.locator('.chat-row').nth(1).click()
    await expect(page.locator('.conversation-person h2')).toHaveText('测试买家 1')
    await expect(page.locator('.message-bubble')).toHaveCount(100)
    release()
    await page.getByRole('button', { name: '刷新数据', exact: true }).click()
    await expect(page.locator('.conversation-person h2')).toHaveText('测试买家 1')
    await expect(page.getByText('stale response', { exact: true })).toHaveCount(0)
  } finally { release?.() }
})

test('expired session clears sensitive state even during refresh', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('dashboard_token', 'test-only-token'))
  await mockApi(page, fixtures(4))
  await page.goto('/')
  await page.locator('.chat-row').first().click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await page.route('**/api/stats', route => route.fulfill({ status: 401, json: { detail: 'expired' } }))
  await page.getByRole('button', { name: '刷新数据', exact: true }).click()
  await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
  await expect(page.locator('.chat-row')).toHaveCount(0)
  expect(await page.evaluate(() => localStorage.getItem('dashboard_token'))).toBe(null)
})

test('unavailable browser storage does not prevent login', async ({ page }) => {
  await page.addInitScript(() => {
    for (const name of ['localStorage', 'sessionStorage']) Object.defineProperty(window, name, { get() { throw new DOMException('Storage disabled', 'SecurityError') } })
  })
  await mockApi(page, fixtures(1))
  await page.route('**/api/session', route => route.request().headers()['x-dashboard-token'] ? route.fulfill({ json: { authenticated: true, requires_token: true } }) : route.fulfill({ status: 401, json: {} }))
  await page.goto('/')
  await page.getByLabel('工作台密码', { exact: true }).fill('test-only-password')
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  await expect(page.locator('.chat-row')).toHaveCount(1)
})

test('compact login keeps controls in one centered panel', async ({ page }) => {
  await page.route('**/api/session', route => route.fulfill({ status: 401, json: { detail: '需要登录' } }))
  for (const width of [1440, 375, 320]) {
    await page.setViewportSize({ width, height: 812 })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: '登录工作台' })).toBeVisible()
    await expect(page.locator('.login-card')).toHaveCount(1)
    await expect(page.locator('.login-story, .story-features, .login-readonly')).toHaveCount(0)
    await expect(page.locator('.password-recovery')).toHaveJSProperty('open', false)
    const card = await page.locator('.login-card').boundingBox()
    expect(Math.abs(card.x + card.width / 2 - width / 2)).toBeLessThan(2)
    expect(card.height).toBeLessThan(500)
    const field = await page.locator('.password-field').boundingBox()
    const submit = await page.getByRole('button', { name: '进入工作台' }).boundingBox()
    expect(Math.abs(submit.width - field.width)).toBeLessThan(2)
    expect(submit.height).toBeGreaterThanOrEqual(48)
    expect(await page.locator('#workspace-password').evaluate(element => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(16)
    await expect(page.getByRole('button', { name: '显示密码' })).toBeVisible()
    await expect(page.getByRole('button', { name: '进入工作台' })).toBeVisible()
    await noHorizontalOverflow(page)
  }
})

test('tool-first layout prioritizes records without duplicate helper copy', async ({ page }) => {
  await mockApi(page)
  await page.goto('/')
  await expect(page.locator('.chat-row').first()).toBeVisible()
  await expect(page.getByRole('heading', { name: '选择会话查看消息' })).toBeVisible()
  await expect(page.locator('.sidebar-note, .sidebar-signature, .page-eyebrow, .page-description, .workspace-section-heading, .workspace-footer, .details-tips, .empty-feature-list')).toHaveCount(0)
  await expect(page.locator('.chat-details')).toHaveCount(0)
  await expect(page.locator('.stat-card:visible')).toHaveCount(4)
  expect((await page.locator('.stat-grid').boundingBox()).height).toBeLessThanOrEqual(70)
  expect((await page.locator('.inbox-workspace').boundingBox()).height).toBeGreaterThan(960 * .72)
  expect(await page.locator('.chat-row-heading strong').first().evaluate(element => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(14)
  expect(await page.locator('.chat-row-meta').first().evaluate(element => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(13)
  await page.locator('.chat-row').first().click()
  await expect(page.locator('.chat-details')).toBeVisible()
  await expect(page.locator('.conversation-footer')).toHaveCount(0)
  await page.setViewportSize({ width: 375, height: 812 })
  await page.getByRole('button', { name: '返回会话列表' }).click()
  await expect(page.locator('.stat-card:visible')).toHaveCount(4)
  expect((await page.locator('.inbox-workspace').boundingBox()).height).toBeGreaterThan(812 * .5)
  await noHorizontalOverflow(page)
})

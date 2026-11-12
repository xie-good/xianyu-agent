import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir } from 'node:fs/promises'

const stats = { total_chats: 1, total_messages: 101, total_items: 0, buyer_messages: 51 }
function rows(start) { return Array.from({ length: 101 }, (_, index) => ({ id: start + index, role: index % 2 ? 'assistant' : 'user', content: 'record-' + (start + index), timestamp: '2026-11-11 09:12:00' })) }
async function api(page, state) {
  await page.route('**/api/**', route => {
    const pathname = new URL(route.request().url()).pathname
    if (pathname === '/api/session') return route.fulfill({ json: { authenticated: true, requires_token: state.requiresToken ?? true } })
    if (pathname === '/api/chats') return route.fulfill({ json: [{ chat_id: 'retained', buyer_name: '测试买家', item_id: 'test-item', msg_count: 101, bargain_count: 0 }] })
    if (pathname === '/api/stats') return route.fulfill({ json: stats })
    if (pathname === '/api/items') return route.fulfill({ json: [] })
    return route.fulfill({ json: { chat_id: 'retained', messages: state.messages ?? [] } })
  })
}

test('retention rotation at constant count preserves reading and signals updates', async ({ page }) => {
  const state = { messages: rows(1) }
  await api(page, state)
  await page.goto('/')
  await page.locator('.chat-row').click()
  await expect(page.locator('.message-bubble')).toHaveCount(100)
  await expect(page.locator('.message-bubble').first()).toHaveText('record-2')
  await page.locator('.message-scroll').evaluate(element => { element.scrollTop = 0; element.dispatchEvent(new Event('scroll')) })
  state.messages = rows(2)
  await page.getByRole('button', { name: '刷新数据', exact: true }).click()
  await expect(page.getByRole('button', { name: '查看最新消息' })).toBeVisible()
  await expect(page.locator('.message-bubble').first()).toHaveText('record-2')
  await expect(page.locator('.message-bubble').last()).toHaveText('record-101')
  await page.getByRole('button', { name: '查看最新消息' }).click()
  await expect(page.locator('.message-bubble').last()).toHaveText('record-102')
  state.messages = rows(3)
  await page.getByRole('button', { name: '刷新数据', exact: true }).click()
  await expect(page.locator('.message-bubble').last()).toHaveText('record-103')
  await expect(page.getByRole('button', { name: '查看最新消息' })).toHaveCount(0)
  await page.getByRole('button', { name: '更早的消息' }).click()
  await expect(page.locator('.message-bubble').first()).toHaveText('record-3')
  state.messages = rows(4)
  await page.getByRole('button', { name: '刷新数据', exact: true }).click()
  await expect(page.getByRole('button', { name: '查看最新消息' })).toBeVisible()
  await expect(page.locator('.message-bubble').first()).toHaveText('record-3')
})

test('HTML or false session responses never authenticate the UI', async ({ page }) => {
  let html = true
  await page.route('**/api/session', route => html ? route.fulfill({ contentType: 'text/html', body: '<html>Proxy error</html>' }) : route.fulfill({ json: { authenticated: false, requires_token: true } }))
  await page.goto('/')
  await expect(page.locator('#password-error')).toContainText('响应无法解析')
  await expect(page.locator('.workspace')).toHaveCount(0)
  html = false
  await page.reload()
  await expect(page.locator('#password-error')).toContainText('无效数据')
  await expect(page.locator('.workspace')).toHaveCount(0)
})

test('malformed 200 data has explicit errors rather than false empty or fresh states', async ({ page }) => {
  await api(page, {})
  for (const endpoint of ['chats', 'stats', 'items']) await page.route('**/api/' + endpoint, route => route.fulfill({ json: {} }))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '暂时无法加载会话' })).toBeVisible()
  await expect(page.locator('.stat-value').first()).toHaveText('—')
  await expect(page.locator('.chat-list')).toContainText('无效数据')
  await page.getByRole('button', { name: '商品资料', exact: true }).click()
  await expect(page.getByRole('heading', { name: '商品资料暂时不可用' })).toBeVisible()
  await expect(page.locator('.catalog-panel')).toContainText('无效数据')
})

test('local no-token mode stays usable without a fake logout control', async ({ page }) => {
  await api(page, { requiresToken: false })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '会话工作台', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '退出登录' })).toHaveCount(0)
  await page.locator('.chat-row').click()
  await expect(page.locator('.history-toolbar')).toContainText('0–0 / 0')
  await expect(page.getByText('这段会话暂时没有消息。')).toBeVisible()
})

test('mobile login themes, keyboard access, and unsupported password feedback', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.route('**/api/session', route => route.fulfill({ status: 401, json: {} }))
  await page.goto('/')
  await expect(page.getByLabel('工作台密码', { exact: true })).toBeFocused()
  await mkdir('test-results/previews', { recursive: true })
  await page.screenshot({ path: 'test-results/previews/login-mobile.png', fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.getByRole('button', { name: '切换到深色模式' }).click()
  await page.screenshot({ path: 'test-results/previews/login-mobile-dark.png', fullPage: true })
  const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  expect(audit.violations.map(issue => issue.id)).toEqual([])
  await page.getByLabel('工作台密码', { exact: true }).fill('中文密码')
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.locator('#password-error')).toContainText('ASCII')
  await page.getByLabel('工作台密码', { exact: true }).fill(' ascii ')
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.locator('#password-error')).toContainText('首尾空格')
})

test('1366px and phone details retain IDs, keyboard focus, and copy feedback', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await api(page, { messages: rows(1) })
  for (const width of [1366, 375]) {
    await page.setViewportSize({ width, height: 812 })
    await page.goto('/')
    await expect(page.locator('.stat-card:visible')).toHaveCount(4)
    await page.locator('.chat-row').click()
    const trigger = page.getByRole('button', { name: '打开会话详情' })
    await trigger.click()
    const dialog = page.getByRole('dialog', { name: '会话详情' })
    await expect(dialog).toBeVisible()
    await expect(dialog.getByText('test-item', { exact: true })).toBeVisible()
    await expect(dialog.locator('.chat-id')).toHaveText('retained')
    await dialog.getByRole('button', { name: '复制会话 ID' }).click()
    await expect(dialog.getByRole('status')).toContainText('已复制')
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => Boolean(document.activeElement.closest('dialog')))).toBe(true)
    await expect(dialog.getByRole('button', { name: '关闭会话详情' })).toBeFocused()
    await page.keyboard.press('Shift+Tab')
    await expect(dialog.getByRole('button', { name: '复制会话 ID' })).toBeFocused()
    const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
    expect(audit.violations.map(issue => ({ id: issue.id, nodes: issue.nodes.map(node => node.target) }))).toEqual([])
    await page.screenshot({ path: 'test-results/previews/details-' + width + '.png', fullPage: true })
    await page.keyboard.press('Escape')
    await expect(dialog).not.toBeVisible()
    await expect(trigger).toBeFocused()
  }
})

test('short screens expose all metrics without clipping the overview', async ({ page }) => {
  await api(page, {})
  for (const width of [812, 375]) {
    await page.setViewportSize({ width, height: 375 })
    await page.goto('/')
    await page.getByLabel('查看数据概览').click()
    await expect(page.locator('.compact-overview-grid div')).toHaveCount(4)
    await expect(page.locator('.compact-overview-grid')).toBeVisible()
    const bounds = await page.locator('.compact-overview-grid').boundingBox()
    expect(bounds.x).toBeGreaterThanOrEqual(0)
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(width)
  }
})

test('catalog paging returns to the first result and stays keyboard-scrollable', async ({ page }) => {
  await api(page, {})
  await page.route('**/api/items', route => route.fulfill({ json: Array.from({ length: 72 }, (_, index) => ({ item_id: 'item-' + index, title: '商品资料 ' + index, price: 88, description: '测试商品说明。', last_updated: '2026-11-11 09:12:00' })) }))
  await page.goto('/')
  await page.getByRole('button', { name: '商品资料', exact: true }).click()
  const results = page.getByRole('region', { name: '商品结果' })
  await expect(page.locator('.product-card')).toHaveCount(24)
  await results.evaluate(element => { element.scrollTop = element.scrollHeight })
  expect(await results.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
  await page.getByRole('button', { name: '下一页', exact: true }).click()
  await expect(page.locator('.product-card').first()).toContainText('商品资料 24')
  await expect.poll(() => results.evaluate(element => element.scrollTop)).toBe(0)
  await results.focus()
  await expect(results).toBeFocused()
  await page.keyboard.press('ArrowDown')
  await expect.poll(() => results.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
})

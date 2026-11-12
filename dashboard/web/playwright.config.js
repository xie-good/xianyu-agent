import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  outputDir: './test-results/runs',
  timeout: 45000,
  expect: { timeout: 8000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: process.env.DASHBOARD_TEST_URL || 'http://127.0.0.1:8080',
    viewport: { width: 1440, height: 960 },
    locale: 'zh-CN', timezoneId: 'Asia/Shanghai',
    headless: true,
    launchOptions: { executablePath: process.env.DASHBOARD_BROWSER_PATH || (process.platform === 'win32' ? 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' : undefined) },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
})

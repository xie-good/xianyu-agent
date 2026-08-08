import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // 开发时把 API 请求代理到 FastAPI，避免跨域
    proxy: {
      '/api': 'http://127.0.0.1:8080',
    },
  },
})

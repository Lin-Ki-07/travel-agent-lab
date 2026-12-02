import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 开发时把 /api 转发到本地 FastAPI（uvicorn 默认 8000 端口），无需修改后端 CORS。
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/mobile-sync': {
        target: 'http://127.0.0.1:8766',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/mobile-sync/, ''),
      },
      '/api': process.env.TRAVEL_API_TARGET || 'http://127.0.0.1:8000',
    },
  },
})

import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 127.0.0.1, not localhost: Node may resolve localhost to ::1 while Django listens on IPv4.
// The API and the SPA share one origin: Vite proxies /api, /admin and /accounts to Django in development.
const backend = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The e2e stack runs a second Vite next to the dev server; separate caches avoid clashes.
  cacheDir: process.env.VITE_CACHE_DIR,
  resolve: { alias: { '@': path.resolve(import.meta.dirname, './src') } },
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': { target: backend, changeOrigin: false },
      '/admin': { target: backend, changeOrigin: false },
      // Google login: allauth's redirect and callback (the callback URI registered at Google).
      '/accounts': { target: backend, changeOrigin: false },
      '/static': { target: backend, changeOrigin: false },
    },
  },
})

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const api = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } }

// The FastAPI app (`uv run luna web`) serves the built site from src/luna/web/dist.
export default defineConfig({
  base: '/',
  plugins: [react()],
  build: {
    outDir: '../src/luna/web/dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: api,
  },
  preview: {
    proxy: api,
  },
})

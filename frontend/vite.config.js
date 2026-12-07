import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import basicSsl from '@vitejs/plugin-basic-ssl'

// Reads the project-root .env (one level up).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '..', '')
  const https = env.VITE_HTTPS === 'true' // phones only allow camera access over HTTPS
  return {
    plugins: [react(), ...(https ? [basicSsl()] : [])],
    server: {
      host: true, // listen on the LAN so a phone can open /camera
      port: Number(env.FRONTEND_PORT || 5187),
      strictPort: true,
      proxy: { '/api': env.BACKEND_INTERNAL_URL || 'http://127.0.0.1:8137' },
    },
  }
})

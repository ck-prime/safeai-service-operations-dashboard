import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const envDir = fileURLToPath(new URL('..', import.meta.url))
  const env = loadEnv(mode, envDir, '')
  const host = process.env.APP_HOST ?? env.APP_HOST ?? '127.0.0.1'
  const apiPort = process.env.API_PORT ?? env.API_PORT ?? '8000'
  const apiHost = host === '0.0.0.0' ? '127.0.0.1' : host === '::' ? '[::1]' : host.includes(':') ? `[${host}]` : host
  const proxy = Object.fromEntries(['/api', '/docs', '/redoc', '/openapi.json']
    .map(path => [path, { target: `http://${apiHost}:${apiPort}` }]))
  const headers = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'no-referrer',
  }
  return {
    envDir,
    plugins: [react(), tailwindcss()],
    server: {
      host,
      port: Number(process.env.WEB_PORT ?? env.WEB_PORT ?? 5173),
      strictPort: true,
      fs: { allow: [fileURLToPath(new URL('.', import.meta.url))] },
      proxy,
      headers,
    },
    preview: { proxy, headers },
    build: {
      rollupOptions: { output: { manualChunks: { charts: ['recharts'] } } },
    },
  }
})

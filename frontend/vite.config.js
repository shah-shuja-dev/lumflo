import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxy API + websocket to the Django dev server so the browser talks to one
// origin (no CORS, no CSRF dance). Start the backend with `manage.py runserver`.
// fs.allow '..' lets the editor import the shipped demo graph in ../workflows
// as its starting template, keeping one source of truth for those files.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    fs: { allow: ['..'] },
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
})

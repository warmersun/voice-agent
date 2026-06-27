import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      '/getToken': 'http://localhost:8000',
      '/lessons': 'http://localhost:8000',
      '/workspace': 'http://localhost:8000',
    },
  },
})

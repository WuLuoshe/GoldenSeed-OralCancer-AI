import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api/patient': 'http://127.0.0.1:8787' } },
  preview: { proxy: { '/api/patient': 'http://127.0.0.1:8787' } },
  build: { rollupOptions: { output: { manualChunks: { three: ['three'], react: ['react', 'react-dom', 'react-router-dom'] } } } }
})


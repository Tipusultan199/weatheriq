import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// VITE_DEMO=1 builds a static copy that reads recorded answers instead of the API (see tools/record_demo.py).
const demo = process.env.VITE_DEMO === '1'

export default defineConfig({
  plugins: [react()],
  base: demo ? './' : '/',
  build: {
    outDir: demo ? 'dist-demo' : 'dist',
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        manualChunks: {
          charts: ['echarts/core', 'echarts/charts', 'echarts/components', 'echarts/renderers'],
          react: ['react', 'react-dom', 'react-router-dom', '@tanstack/react-query'],
        },
      },
    },
  },
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8000' } },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
})

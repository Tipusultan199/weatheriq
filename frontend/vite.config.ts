import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

// VITE_DEMO=1 builds a static copy that reads recorded answers instead of the API (see tools/record_demo.py).
const demo = process.env.VITE_DEMO === '1'
const site = 'https://tipusultan199.github.io/weatheriq/'

/** Title, text and picture that a website or message shows for a link to the demo. */
const linkPreview: Plugin = {
  name: 'link-preview',
  transformIndexHtml: () =>
    Object.entries({
      'og:type': 'website',
      'og:url': site,
      'og:title': 'WeatherIQ: pricing, market and launch platform for building wraps',
      'og:description':
        'Live demo of a portfolio project: 13 pages on margin, prices, 50 state markets, demand and a product launch. Public market data, synthetic sales.',
      'og:image': `${site}preview.png`,
      'og:image:width': '1280',
      'og:image:height': '640',
      'twitter:card': 'summary_large_image',
    }).map(([property, content]) => ({ tag: 'meta', attrs: { property, content }, injectTo: 'head' })),
}

export default defineConfig({
  plugins: [react(), demo && linkPreview],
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

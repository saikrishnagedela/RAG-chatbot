import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
      // Direct passthrough so /chat, /search, etc. work.
      '/health':     'http://localhost:5000',
      '/stats':      'http://localhost:5000',
      '/share':      'http://localhost:5000',
      '/title':      'http://localhost:5000',
      '/poster':     'http://localhost:5000',
      '/movie':      'http://localhost:5000',
      '/reviews':    'http://localhost:5000',
      '/watchlist':  'http://localhost:5000',
      '/favorites':  'http://localhost:5000',
      '/chats':      'http://localhost:5000',
      '/auth':       'http://localhost:5000',
      '/llm':        'http://localhost:5000',
      '/static':     'http://localhost:5000',
      '/analytics':  'http://localhost:5000',
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    target: 'es2020',
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom', 'react-router-dom'],
          motion: ['framer-motion'],
          charts: ['marked'],
        },
      },
    },
  },
});

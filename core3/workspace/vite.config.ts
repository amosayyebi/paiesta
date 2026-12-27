import { defineConfig } from 'vite';
export default defineConfig({
  server: { host: '127.0.0.1', proxy: { '/api': 'http://127.0.0.1:18893', '/health': 'http://127.0.0.1:18893' } },
  build: { outDir: '../web', emptyOutDir: true }
});

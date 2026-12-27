import { defineConfig } from 'vite';

export default defineConfig({
  server: { host: '127.0.0.1', proxy: { '/v1': 'http://127.0.0.1:8892', '/health': 'http://127.0.0.1:8892' } },
  build: { outDir: '../payload/core/workspace-ui', emptyOutDir: true }
});

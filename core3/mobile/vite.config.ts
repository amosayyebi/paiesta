import { defineConfig } from 'vite';

const target = process.env.PAIESTA_PREVIEW_API || 'http://127.0.0.1:18893';
export default defineConfig({
  base: './',
  server: { proxy: { '/api': target, '/health': target } },
  preview: { proxy: { '/api': target, '/health': target } },
});

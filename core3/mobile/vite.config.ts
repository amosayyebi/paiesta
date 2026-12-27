import { defineConfig } from 'vite';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const target = process.env.PAIESTA_PREVIEW_API || 'http://127.0.0.1:18893';
export default defineConfig(({ mode }) => ({
  base: './',
  server: { proxy: { '/api': target, '/health': target } },
  preview: { proxy: { '/api': target, '/health': target } },
  plugins: mode === 'pwa' ? [{
    name: 'paiesta-pwa-shell',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const files = [...new Set([...Object.keys(bundle), 'index.html', 'icon.svg', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'apple-touch-icon.png'])].sort();
      const hash = createHash('sha256').update(JSON.stringify(files));
      for (const file of files) {
        const item = bundle[file];
        if (item) hash.update(item.type === 'chunk' ? item.code : item.source);
        else if (file !== 'index.html') hash.update(readFileSync(new URL('./public/' + file, import.meta.url)));
      }
      const version = hash.digest('hex').slice(0, 16);
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: `
const scope = self.registration.scope;
const prefix = 'paiesta-shell:' + scope + ':';
const cacheName = prefix + '${version}';
const assets = ${JSON.stringify(files)}.map(file => new URL(file, scope).href);
const index = new URL('index.html', scope).href;
self.addEventListener('install', event => event.waitUntil(
  caches.open(cacheName).then(cache => cache.addAll(assets)).then(() => self.skipWaiting())
));
self.addEventListener('activate', event => event.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith(prefix) && key !== cacheName).map(key => caches.delete(key)))).then(() => self.clients.claim())
));
self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET' || request.headers.has('Authorization')) return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.mode === 'navigate' && (url.href === scope || url.href === index)) {
    event.respondWith(fetch(request).catch(() => caches.open(cacheName).then(cache => cache.match(index))));
  } else if (assets.includes(url.href)) {
    event.respondWith(caches.open(cacheName).then(cache => cache.match(request)).then(response => response || fetch(request)));
  }
});
` });
    },
  }] : [],
}));

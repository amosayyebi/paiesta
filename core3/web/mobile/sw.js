
const scope = self.registration.scope;
const prefix = 'paiesta-shell:' + scope + ':';
const cacheName = prefix + '3034fe74ab6f5e0e';
const assets = ["apple-touch-icon.png","assets/index-Dm9VOsae.css","assets/index-Dv2zw-Yk.js","icon-192.png","icon-512.png","icon.svg","index.html","manifest.webmanifest"].map(file => new URL(file, scope).href);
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

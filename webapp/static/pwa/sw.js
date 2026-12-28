/* Cache only public install assets. Market data, authentication and API calls use the network. */
const CACHE = 'solivag-pwa-v1';
const OFFLINE = '/static/pwa/offline.html';
const PUBLIC = [OFFLINE, '/static/pwa/icon-180.png', '/static/pwa/icon-192.png', '/static/pwa/icon-512.png'];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PUBLIC)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith('solivag-pwa-') && key !== CACHE).map(key => caches.delete(key))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const request = event.request, url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin ||
      url.pathname.startsWith('/api/') || request.headers.has('Authorization') ||
      request.headers.has('X-Telegram-Init-Data')) return;
  if (request.mode === 'navigate' && (url.pathname === '/charts' || url.pathname === '/charts/')) {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE)));
  } else if (PUBLIC.includes(url.pathname)) {
    event.respondWith(caches.match(request).then(cached => cached || fetch(request)));
  }
});

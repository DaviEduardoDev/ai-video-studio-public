/* Lightweight Service Worker for PWA installability without intercepting static/media/API traffic */
const CACHE_NAME = 'bearpixel-publica-v7';

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (
    url.origin !== self.location.origin ||
    url.pathname.startsWith('/api/') ||
    url.pathname.startsWith('/static/') ||
    event.request.mode !== 'navigate'
  ) {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match('/'))
  );
});

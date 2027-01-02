const CACHE_NAME = 'bihar-si-pro-v10';

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

function isAudioRequest(request) {
  const url = request.url.toLowerCase();
  if (request.destination === 'audio') return true;
  if (request.headers.has('range')) return true;
  return /\.(mp3|m4a|wav|ogg|aac|opus)(\?|#|$)/.test(url);
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  // Never store audio/MP3 files in iPad CacheStorage — always stream online
  if (isAudioRequest(req)) return;
  event.respondWith(
    fetch(req)
      .then((response) => {
        if (response && response.ok && response.status === 200) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        }
        return response;
      })
      .catch(() => caches.match(req))
  );
});

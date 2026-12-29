/* 보드게임 턴 타이머 — 오프라인 앱 셸 서비스워커 */
const CACHE = 'bgt-shell-v15';
const ASSETS = [
  './',
  './index.html',
  './huni-avatar.png',
  './manifest.json',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-512.png',
  './splash-icon.webp',
  './splash-icon-pressed.webp',
  './btn-3d-base.webp',
  './btn-3d-pressed.webp',
  './btn-3d-square-base.webp',
  './btn-3d-square-pressed.webp',
  './btn-3d-hex-base.webp',
  './btn-3d-hex-pressed.webp',
  './btn-3d-base-mask.png',
  './btn-3d-pressed-mask.png',
  './btn-3d-square-base-mask.png',
  './btn-3d-square-pressed-mask.png',
  './btn-3d-hex-base-mask.png',
  './btn-3d-hex-pressed-mask.png',
  './laugh.mp3'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(ASSETS))
      .catch(() => {})
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  let url;
  try { url = new URL(req.url); } catch { return; }
  if (url.origin !== location.origin) return;

  event.respondWith(
    caches.match(req).then((hit) => {
      if (hit) {
        // 캐시 우선 응답 + 백그라운드에서 최신본 갱신
        fetch(req).then((res) => {
          if (res && res.ok) caches.open(CACHE).then((c) => c.put(req, res)).catch(() => {});
        }).catch(() => {});
        return hit;
      }
      return fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      }).catch(() => caches.match('./index.html'));
    })
  );
});

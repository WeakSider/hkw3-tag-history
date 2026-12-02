/* Service worker: app shell cache-first, data.bin cached + background refresh on request */
const V = 'th-shell-b20af0b366';
const DATA = 'th-data';
const SHELL = ['./', 'index.html', 'app.css', 'app.js', 'manifest.webmanifest', 'icons/icon.svg',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-512-maskable.png', 'icons/apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(V);
    await c.addAll(SHELL.map(u => new Request(u, { cache: 'reload' })));
    const d = await caches.open(DATA);
    if (!(await d.match('data.bin'))) {
      try { const r = await fetch('data.bin', { cache: 'reload' }); if (r.ok) await d.put('data.bin', r); } catch (err) { /* offline */ }
    }
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== V && k !== DATA) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  if (url.pathname.endsWith('/data.bin')) {
    if (req.cache === 'no-store') {            // explicit update check from the app
      e.respondWith((async () => {
        try {
          const r = await fetch('data.bin', { cache: 'no-cache' });
          if (r.ok) { const d = await caches.open(DATA); await d.put('data.bin', r.clone()); }
          return r;
        } catch (err) {
          return (await caches.match('data.bin', { cacheName: DATA })) || Response.error();
        }
      })());
      return;
    }
    e.respondWith((async () => {             // normal start: cached copy, instant + offline
      const d = await caches.open(DATA);
      const hit = await d.match('data.bin');
      if (hit) return hit;
      const r = await fetch(req);
      if (r.ok) await d.put('data.bin', r.clone());
      return r;
    })());
    return;
  }

  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      const c = await caches.open(V);
      return (await c.match('./')) || (await c.match('index.html')) || fetch(req);
    })());
    return;
  }

  e.respondWith((async () => {
    const hit = await caches.match(req, { ignoreSearch: true, cacheName: V });
    return hit || fetch(req);
  })());
});

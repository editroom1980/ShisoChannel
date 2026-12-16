// 電波の無い所でも開けるように、ページの部品を端末にしまっておく。
// 電波があれば新しい部品を取ってしまい直す。3秒で返事が無いか、電波が無ければ、しまった物を使う。
const V = 'doui-3';
const FILES = ['./', 'index.html', 'style.css', 'bunmen.js', 'app.js', 'manifest.webmanifest', 'icon-180.png', 'icon-512.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith((async () => {
    const cache = await caches.open(V);
    const net = fetch(req, { cache: 'no-cache' }).then(res => { if (res.ok) cache.put(req, res.clone()); return res; });
    const late = new Promise(r => setTimeout(r, 3000));
    try {
      const res = await Promise.race([net, late]);
      if (res) return res;
    } catch (_) { /* 電波が無い */ }
    const hit = await cache.match(req, { ignoreSearch: true });
    return hit || net;
  })());
});

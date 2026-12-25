const CAIXA = 'decisao2-v1';
const TUDO = ['./', 'a.html', 'b.html', 'c.html', 'a.js', 'b.js', 'c.js', 'comum.css', 'comum.js', 'itens.js', 'corte.jpg', 'corte.mp4', 'a.jpg', 'b.jpg', 'c.jpg'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CAIXA).then((c) => c.addAll(TUDO)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));

async function daRede(pedido) {
  const r = await fetch(pedido);
  if (r.status === 200) (await caches.open(CAIXA)).put(pedido, r.clone());
  return r;
}

async function responder(pedido) {
  const guardado = await caches.match(pedido, { ignoreSearch: true });
  if (!guardado) return fetch(pedido);
  const prazo = new Promise((ok) => { setTimeout(() => ok(guardado), 1500); });
  return Promise.race([daRede(pedido).catch(() => guardado), prazo]);
}

self.addEventListener('fetch', (e) => {
  if (e.request.method === 'GET' && !e.request.headers.has('range')) e.respondWith(responder(e.request));
});

const VERSAO = 'casca';
const ESPERA = 2500;
const CASCA = ['./', 'base.css', 'app.css', 'pc.css', 'nucleo.mjs', 'envio.mjs', 'folhas.mjs', 'lista.mjs', 'mesa.mjs', 'notas.mjs', 'pc.mjs', 'post.mjs', 'recados.mjs', 'video.mjs', 'app.mjs', 'bricolage.woff2', 'franklin.woff2', 'icone.png', 'manifest.webmanifest'];
const IMAGENS = 'imagens';
const MAXIMO_DE_IMAGENS = 60;
const { caches, clients, registration } = globalThis;
const raiz = new URL('./', registration.scope).href;

async function montar() {
  const cache = await caches.open(VERSAO);
  await cache.addAll(CASCA.map(nome => new Request(nome, { cache: 'no-store' })));
  await globalThis.skipWaiting();
}
async function limpar() {
  const nomes = await caches.keys();
  await Promise.all(nomes.filter(n => ![VERSAO, IMAGENS].includes(n)).map(n => caches.delete(n)));
  await clients.claim();
}
async function imagem(pedido) {
  const cache = await caches.open(IMAGENS);
  const guardada = await cache.match(pedido);
  if (guardada) return guardada;
  const resposta = await fetch(pedido).catch(() => new Response(null, { status: 504 }));
  if (resposta.ok) {
    await cache.put(pedido, resposta.clone());
    const chaves = await cache.keys();
    await Promise.all(chaves.slice(0, -MAXIMO_DE_IMAGENS).map(c => cache.delete(c)));
  }
  return resposta;
}
async function casca(pedido) {
  const cache = await caches.open(VERSAO);
  try {
    const resposta = await fetch(pedido, { cache: 'no-store', signal: AbortSignal.timeout(ESPERA) });
    if (!resposta.ok) return resposta;
    await cache.put(pedido.url.split('?')[0], resposta.clone());
    return resposta;
  } catch (erro) {
    const guardada = await cache.match(pedido, { ignoreSearch: true });
    if (guardada) return guardada;
    throw erro;
  }
}

globalThis.addEventListener('install', e => e.waitUntil(montar()));
globalThis.addEventListener('activate', e => e.waitUntil(limpar()));
globalThis.addEventListener('fetch', e => {
  const { request } = e;
  if (request.method !== 'GET' || !request.url.startsWith(raiz)) return;
  const nome = request.url.slice(raiz.length).split('?')[0];
  if (nome.endsWith('.mp4')) return;
  if (nome.startsWith('img/')) e.respondWith(imagem(request));
  else if (!nome || CASCA.includes(nome)) e.respondWith(casca(request));
});

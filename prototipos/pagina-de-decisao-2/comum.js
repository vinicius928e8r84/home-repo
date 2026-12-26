const LETRA = document.documentElement.dataset.proto;
const CHAVE = 'decisao2-' + LETRA;
const ROTA = document.documentElement.dataset.rota || 'toque';
const ESPERA = 60000;
const $ = (s, r = document) => r.querySelector(s);
const seguro = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const relogio = (ms) => new Date(ms).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
const novoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

const Fila = {
  dados: { respostas: {}, pendentes: [], semRede: false },
  ouvintes: [],
  enviando: false,
  tentativa: 0,

  abrir() {
    try {
      Object.assign(this.dados, JSON.parse(localStorage.getItem(CHAVE) || '{}'));
    } catch { localStorage.removeItem(CHAVE); }
    addEventListener('online', () => this.enviar());
    addEventListener('pageshow', () => this.enviar());
    document.addEventListener('visibilitychange', () => document.hidden || this.enviar());
    setInterval(() => this.avisar(), 1000);
    this.enviar();
  },
  guardar() {
    try { localStorage.setItem(CHAVE, JSON.stringify(this.dados)); } catch { this.semMemoria = true; }
  },
  avisar() { this.ouvintes.forEach((f) => f()); },

  responder(item, valor, rotulo, recado = '') {
    const id = novoId();
    this.dados.respostas[item] = { id, valor, rotulo, recado, em: Date.now(), recebido: 0 };
    this.por({ id, acao: 'responder', item, valor, recado });
  },
  desfazer(item) {
    delete this.dados.respostas[item];
    this.por({ id: novoId(), acao: 'desfazer', item });
  },
  por(pedido) {
    this.dados.pendentes.push({ ...pedido, proto: LETRA });
    this.guardar();
    this.avisar();
    this.enviar();
  },

  async enviar() {
    if (this.enviando || this.dados.semRede || !this.dados.pendentes.length) return;
    this.enviando = true;
    const pedido = this.dados.pendentes[0];
    const chegou = await mandar(ROTA, pedido);
    this.enviando = false;
    if (chegou) this.confirmar(pedido);
    this.tentativa = chegou ? 0 : this.tentativa + 1;
    this.avisar();
    clearTimeout(this.volta);
    this.volta = setTimeout(() => this.enviar(), chegou ? 0 : Math.min(8000, 500 * 2 ** this.tentativa));
  },
  confirmar(pedido) {
    this.dados.pendentes = this.dados.pendentes.filter((p) => p.id !== pedido.id);
    const r = this.dados.respostas[pedido.item];
    if (r && r.id === pedido.id) r.recebido = Date.now();
    this.guardar();
  },
  rede(semRede) {
    this.dados.semRede = semRede;
    this.guardar();
    this.avisar();
    this.enviar();
  },
};

async function mandar(rota, corpo) {
  const corte = new AbortController();
  const prazo = setTimeout(() => corte.abort(), 8000);
  try {
    const r = await fetch(rota, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo), signal: corte.signal });
    return r.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(prazo);
  }
}

function situacao(item) {
  const r = Fila.dados.respostas[item.id];
  if (!r) return null;
  if (!r.recebido) return semResposta(r);
  if (!item.sai || r.valor !== 'sim') return { fase: 'recebido', texto: 'recebido ' + relogio(r.recebido), desfaz: true };
  const sai = r.recebido + ESPERA;
  if (Date.now() < sai) return { fase: 'recebido', texto: 'recebido, sai às ' + relogio(sai + 59999), desfaz: true };
  return { fase: 'saiu', texto: 'saiu ' + relogio(sai), desfaz: false };
}

function semResposta(r) {
  const demora = Fila.dados.semRede || Date.now() - r.em > 1500;
  return { fase: 'guardado', texto: demora ? 'guardado, espera a internet' : 'anotado', desfaz: true };
}

function dita(item) {
  const r = Fila.dados.respostas[item.id];
  const recado = item.tipo === 'post' ? '' : r.recado;
  return seguro(r.rotulo) + (recado ? ` “${seguro(recado.length > 34 ? recado.slice(0, 32).trim() + '...' : recado)}”` : '');
}
const porChegar = () => ITENS.filter((i) => Fila.dados.respostas[i.id] && !Fila.dados.respostas[i.id].recebido).length;
const faltam = () => ITENS.filter((i) => !Fila.dados.respostas[i.id]);

let videoLocal = 'corte.mp4';
async function trazerVideo() {
  try {
    const r = await fetch('corte.mp4');
    if (!r.ok) return;
    videoLocal = URL.createObjectURL(await r.blob());
    document.querySelectorAll('video').forEach((v) => { if (v.paused && !v.currentTime) v.src = videoLocal; });
  } catch { videoLocal = 'corte.mp4'; }
}
const htmlVideo = () => `<div class="filme"><video src="${videoLocal}" poster="corte.jpg" playsinline preload="metadata"></video><button class="tocar" data-acao="tocar" aria-label="Tocar o vídeo"></button></div>`;
function tocar(botao) {
  const v = $('video', botao.parentElement);
  const marca = () => botao.parentElement.classList.toggle('tocando', !v.paused);
  v.onplay = v.onpause = v.onended = marca;
  if (v.paused) v.play().catch(marca); else v.pause();
}
const htmlPagina = (i) => i.texto.map(([t, c]) => `<h3>${t}</h3>` + (Array.isArray(c) ? `<ul>${c.map((x) => `<li>${x}</li>`).join('')}</ul>` : `<p>${c}</p>`)).join('');
const htmlPost = (i, texto) => `<article class="post"><header><i></i><b>Vinicius</b></header><p>${seguro(texto || i.post)}</p></article>`;

function escrever(item, comeco, aoEnviar) {
  const d = document.createElement('dialog');
  d.className = 'escrever';
  const editaPost = item.tipo === 'post';
  const ideia = { post: '', video: 'O que mudar?', pergunta: 'Pode ditar pelo teclado' }[item.tipo] ?? 'Pode ditar pelo teclado';
  const principal = editaPost ? 'Postar assim' : item.tipo === 'video' ? 'Enviar' : `${item.sim}, com este recado`;
  const segundo = editaPost ? 'Guardar sem postar' : item.tipo === 'video' ? '' : 'Mandar só o recado';
  d.innerHTML = `<header><b>${editaPost ? 'Mude o texto' : item.pergunta}</b><button data-fim="fechar">Fechar</button></header>
    <textarea placeholder="${ideia}">${seguro(comeco)}</textarea>
    <button class="forte ${item.sai ? 'sai' : ''}" data-fim="sim">${principal}</button>
    ${segundo ? `<button class="fraco" data-fim="recado">${segundo}</button>` : ''}`;
  document.body.append(d);
  d.showModal();
  const campo = $('textarea', d);
  campo.focus();
  campo.setSelectionRange(campo.value.length, campo.value.length);
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => {
    const fim = e.target.dataset?.fim;
    if (!fim) return;
    if (fim !== 'fechar') {
      if (!campo.value.trim()) return campo.focus();
      const valor = item.tipo === 'video' ? 'recado' : fim;
      const nome = editaPost && fim === 'recado' ? 'Texto guardado' : valor === 'sim' ? item.sim : item.tipo === 'video' ? 'Mudar' : 'Recado';
      aoEnviar(valor, nome, campo.value.trim());
    }
    d.close();
  });
}

function faixa() {
  const f = document.createElement('nav');
  f.className = 'faixa';
  f.innerHTML = `<a href="./">Votar</a><span>${['a', 'b', 'c'].map((l) => `<a href="${l}.html" ${l === LETRA ? 'aria-current="page"' : ''}>${l.toUpperCase()}</a>`).join('')}</span>
    <button data-faixa="rede"></button><button data-faixa="zerar">Zerar</button>`;
  document.body.prepend(f);
  const rotulo = () => {
    const b = $('[data-faixa=rede]', f);
    b.textContent = Fila.dados.semRede ? 'Sem internet' : 'Cortar internet';
    b.classList.toggle('cortada', Fila.dados.semRede);
  };
  f.addEventListener('click', (e) => {
    const o = e.target.dataset?.faixa;
    if (o === 'rede') Fila.rede(!Fila.dados.semRede);
    if (o === 'zerar') { localStorage.removeItem(CHAVE); location.reload(); }
  });
  Fila.ouvintes.push(rotulo);
  rotulo();
}

if (navigator.serviceWorker) navigator.serviceWorker.register('sw.js').catch(() => {});

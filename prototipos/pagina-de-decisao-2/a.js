let adiadas = [];
let trava = 0;
let naTela = null;

const atual = () => faltam().sort((x, y) => adiadas.indexOf(x.id) - adiadas.indexOf(y.id))[0];
const CENAS = {
  pergunta: (i) => `<div class="meio"><h1>${i.pergunta}</h1><p>${i.porque}</p></div>`,
  versao: (i) => CENAS.pergunta(i),
  pagina: (i) => `<h1>${i.titulo}</h1><p>${i.frase}</p>${htmlPagina(i)}`,
  video: () => htmlVideo(),
  post: (i) => `<div class="meio">${htmlPost(i)}</div>`,
};

function desenhar() {
  const i = atual();
  desenharRecibo();
  if (naTela === (i ? i.id : 'fim')) return i || atualizarFim();
  naTela = i ? i.id : 'fim';
  trava = Date.now() + 350;
  const cena = $('#cena');
  cena.style.animation = 'none';
  void cena.offsetWidth;
  cena.style.animation = '';
  cena.scrollTop = 0;
  if (!i) return desenharFim();
  const n = faltam().length;
  $('#conta').innerHTML = `<i style="--feito:${(1 - n / ITENS.length) * 100}%"></i>${n === 1 ? 'Última' : 'Faltam ' + n}`;
  cena.innerHTML = CENAS[i.tipo](i);
  cena.classList.toggle('le', i.tipo === 'pagina');
  $('#doca').innerHTML = `<button class="forte ${i.sai ? 'sai' : ''}" data-acao="sim">${i.sim}</button><button class="fraco" data-acao="nao">Não</button><button class="fraco" data-acao="outro">${i.outro}</button>${n > 1 ? '<button class="fraco" data-acao="depois">Depois</button>' : ''}`;
}

function desenharRecibo() {
  const dados = Fila.dados.respostas;
  const ultima = ITENS.filter((i) => dados[i.id]).sort((x, y) => dados[y.id].em - dados[x.id].em)[0];
  const r = ultima && dados[ultima.id];
  const caixa = $('#recibo');
  const html = r && atual() ? reciboDe(ultima) : '';
  if (caixa.dataset.html !== html) {
    caixa.innerHTML = html;
    caixa.dataset.html = html;
  }
  caixa.className = r && !r.recebido ? 'guardado' : '';
}
function reciboDe(i) {
  const s = situacao(i);
  return `<span><b>${dita(i)}</b><small>${s.texto}</small></span>${s.desfaz ? `<button data-acao="desfazer" data-item="${i.id}">Desfazer</button>` : ''}`;
}

function linhas() {
  return ITENS.map((i) => {
    const s = situacao(i);
    return `<li><span>${i.curto}: <b>${dita(i)}</b><small>${s.texto}</small></span>${s.desfaz ? `<button data-acao="desfazer" data-item="${i.id}">Desfazer</button>` : ''}</li>`;
  }).join('');
}
function desenharFim() {
  const cena = $('#cena');
  $('#conta').innerHTML = '';
  $('#doca').innerHTML = '';
  cena.innerHTML = `<h1></h1><ul class="lista"></ul>`;
  cena.classList.remove('le');
  atualizarFim();
}
function atualizarFim() {
  const novo = linhas();
  const lista = $('.lista');
  $('#cena h1').textContent = porChegar() ? 'Deixe aberto até chegar tudo.' : 'Acabou. Pode fechar.';
  if (lista.dataset.html !== novo) { lista.innerHTML = novo; lista.dataset.html = novo; }
}

function responder(i, valor, rotulo, recado) {
  Fila.responder(i.id, valor, rotulo, recado);
}
function abrirEscrita(i) {
  const v = $('video');
  if (v) v.pause();
  const tempo = v && v.currentTime > 1 ? `Em 0:${String(Math.floor(v.currentTime)).padStart(2, '0')}: ` : '';
  escrever(i, i.post || tempo, (valor, rotulo, recado) => responder(i, valor, rotulo, recado));
}

const ACOES = {
  sim: (i) => responder(i, 'sim', i.sim),
  nao: (i) => responder(i, 'nao', i.nao),
  outro: abrirEscrita,
  depois: (i) => { adiadas = adiadas.filter((x) => x !== i.id).concat(i.id); desenhar(); },
  tocar: (i, b) => tocar(b),
  desfazer: (i, b) => { adiadas = adiadas.filter((x) => x !== b.dataset.item); naTela = null; Fila.desfazer(b.dataset.item); },
};
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-acao]');
  if (!b || Date.now() < trava) return;
  ACOES[b.dataset.acao](atual(), b);
});
Fila.ouvintes.push(desenhar);
Fila.abrir();
faixa();
desenhar();
trazerVideo();

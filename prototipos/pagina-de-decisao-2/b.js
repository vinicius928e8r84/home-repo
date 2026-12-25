const PRECISA = ITENS.filter((i) => i.sai || i.tipo === 'video');
const SOZINHA = ITENS.filter((i) => !PRECISA.includes(i));
const NUMEROS = ['Nada espera você. Pode fechar.', '1 coisa espera você', '2 coisas esperam você', '3 coisas esperam você'];
let trava = 0;

const LINHAS = {
  versao: ['PerpetualMiner 0.4.60', 'O som voltou nos Cartões'],
  video: ['Vídeo Slop cannon', '38 segundos'],
  post: ['Post no X', 'Assistir série não ensina...'],
};

const botao = (i, acao, texto, tipo) => `<button class="${tipo}" data-acao="${acao}" data-item="${i.id}">${texto}</button>`;
const forte = (i) => (i.sai ? 'forte sai' : 'forte');

function espera(i) {
  const [nome, resumo] = LINHAS[i.id];
  const direto = i.tipo === 'versao' ? botao(i, 'sim', i.sim, forte(i)) : botao(i, 'ver', 'Ver', 'forte');
  return `<div class="fila"><button class="abre" data-acao="ver" data-item="${i.id}">${i.tipo === 'video' ? '<i class="capa"></i>' : ''}<span><b>${nome}</b><small>${resumo}</small></span></button>${direto}</div>`;
}
const segue = (i) => `<div class="fila leve"><button class="abre" data-acao="ver" data-item="${i.id}"><span>${i.seguir}</span></button>${botao(i, 'nao', 'Segurar', 'fraco')}</div>`;
function dito(i) {
  const s = situacao(i);
  return `<div class="fila dito ${s.fase}" role="status"><span><b>${i.curto}: ${dita(i)}</b><small>${s.texto}</small></span>${s.desfaz ? botao(i, 'desfazer', 'Desfazer', '') : ''}</div>`;
}

function por(caixa, html) {
  if (caixa.dataset.html === html) return;
  caixa.innerHTML = html;
  caixa.dataset.html = html;
}
function desenhar() {
  const respondido = (i) => Fila.dados.respostas[i.id];
  const n = PRECISA.filter((i) => !respondido(i)).length;
  por($('#voce'), `<h1>${n || !porChegar() ? NUMEROS[n] : 'Deixe aberto até chegar tudo'}</h1>` + PRECISA.map((i) => (respondido(i) ? dito(i) : espera(i))).join(''));
  por($('#sozinhas'), '<h2>Estas seguem às 18h</h2><p>Se concorda, não faça nada.</p>' + SOZINHA.map((i) => (respondido(i) ? dito(i) : segue(i))).join(''));
}

function responder(i, valor, rotulo, recado) {
  trava = Date.now() + 600;
  $('.sala')?.close();
  Fila.responder(i.id, valor, rotulo, recado);
}
function ver(i) {
  trava = Date.now() + 600;
  const d = document.createElement('dialog');
  d.className = 'sala';
  const so = SOZINHA.includes(i);
  const dentro = i.tipo === 'pagina' ? `<h1>${i.titulo}</h1><p>${i.frase}</p>${htmlPagina(i)}` : i.tipo === 'post' ? htmlPost(i) : `<h1>${i.pergunta}</h1><p>${i.porque}</p>`;
  d.innerHTML = `<button class="volta" data-acao="fechar">Voltar</button>
    <section tabindex="-1" autofocus class="${i.tipo === 'video' ? 'preto' : ''}">${i.tipo === 'video' ? htmlVideo() : dentro}</section>
    <div class="botoes">${botao(i, so ? 'fechar' : 'sim', so ? 'Pode seguir' : i.sim, forte(i))}${botao(i, 'nao', so ? 'Segurar' : 'Não', 'fraco')}${botao(i, 'outro', i.outro, 'fraco')}</div>`;
  document.body.append(d);
  d.showModal();
  d.addEventListener('close', () => d.remove());
  if (i.tipo === 'video') tocar($('.tocar', d));
}
function abrirEscrita(i) {
  const v = $('.sala video');
  if (v) v.pause();
  const tempo = v && v.currentTime > 1 ? `Em 0:${String(Math.floor(v.currentTime)).padStart(2, '0')}: ` : '';
  escrever(i, i.post || tempo, (valor, rotulo, recado) => responder(i, valor, rotulo, recado));
}

const ACOES = {
  sim: (i) => responder(i, 'sim', i.sim),
  nao: (i) => responder(i, 'nao', SOZINHA.includes(i) ? 'Segurar' : i.nao),
  outro: abrirEscrita,
  ver,
  fechar: () => $('.sala').close(),
  tocar: (i, b) => tocar(b),
  desfazer: (i) => { trava = Date.now() + 600; Fila.desfazer(i.id); },
};
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-acao]');
  if (!b || Date.now() < trava) return;
  ACOES[b.dataset.acao](ITENS.find((i) => i.id === b.dataset.item), b);
});

Fila.ouvintes.push(desenhar);
Fila.abrir();
faixa();
desenhar();
trazerVideo();

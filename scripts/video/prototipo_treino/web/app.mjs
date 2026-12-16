import * as nucleo from './nucleo.mjs';
import * as som from './som.mjs';
import { leitura, palavraNoTempo, palavrasParaVer, relogio } from './partes.mjs';

const { document, location, history, URL, requestAnimationFrame, performance } = globalThis;

const VARIANTES = {
  a: { nome: 'Pauta', modulo: () => import('./a.mjs') },
  b: { nome: 'Estúdio', modulo: () => import('./b.mjs') },
  c: { nome: 'Palco', modulo: () => import('./c.mjs') },
};
const CHAVES = Object.keys(VARIANTES);
const ACOES = {
  modelo: () => nucleo.ouvirModelo(), voce: () => nucleo.ouvirVoce(), dois: () => nucleo.ouvirOsDois(),
  ponto: () => nucleo.ouvirPonto(), gravar: () => nucleo.alternarGravacao(), limpar: () => nucleo.limparSelecao(),
  parar: () => nucleo.pararSom(), frase: alvo => nucleo.irPara(alvo.dataset.id), tentativa: alvo => nucleo.fixar(alvo.dataset.id),
  anterior: () => nucleo.passo(-1), proxima: () => nucleo.passo(1), variante: alvo => trocar(Number(alvo.dataset.passo)),
};
const TECLAS = {
  Enter: ACOES.modelo, m: ACOES.modelo, v: ACOES.voce, d: ACOES.dois, t: ACOES.ponto,
  ArrowUp: ACOES.anterior, ArrowDown: ACOES.proxima, Escape: sair,
  ArrowLeft: evento => andar(-1, evento.shiftKey), ArrowRight: evento => andar(1, evento.shiftKey),
  1: () => ir('a'), 2: () => ir('b'), 3: () => ir('c'),
};

const pedida = new URL(location.href).searchParams.get('variant');
const chave = CHAVES.includes(pedida) ? pedida : 'a';
const palco = document.getElementById('palco');
let variante = null;
let arrasto = null;

function ir(nova) {
  const url = new URL(location.href);
  url.searchParams.set('variant', nova);
  location.assign(url);
}

function trocar(passo) {
  ir(CHAVES[(CHAVES.indexOf(chave) + passo + CHAVES.length) % CHAVES.length]);
}

function sair() {
  if (nucleo.estado.tocando) nucleo.pararSom();
  else nucleo.limparSelecao();
}

function andar(passo, estender) {
  const total = nucleo.frase().palavras.length;
  const atual = nucleo.estado.selecao;
  if (!atual) return nucleo.selecionar(passo > 0 ? 0 : total - 1, passo > 0 ? 0 : total - 1);
  if (estender) return nucleo.selecionar(atual.de, Math.min(total - 1, Math.max(atual.de, atual.ate - 1 + passo)));
  const de = Math.min(total - 1, Math.max(0, atual.de + passo));
  return nucleo.selecionar(de, de);
}

function contexto() {
  const estado = nucleo.estado;
  const frase = nucleo.frase();
  const faixa = nucleo.faixa();
  const tentativa = nucleo.tentativaAtual();
  return {
    estado, frase, faixa, tentativa, inteira: nucleo.inteira(), pendente: nucleo.pendente(),
    palavras: palavrasParaVer(frase, tentativa, faixa), leitura: leitura(frase, tentativa, estado.dados, faixa),
    daFaixa: nucleo.tentativasDaFaixa(), daFrase: nucleo.tentativasDaFrase(),
    feitas: new Set(estado.tentativas.map(t => t.frase)),
  };
}

function pintar() {
  if (!variante || !nucleo.estado.dados) return;
  const ctx = contexto();
  document.documentElement.dataset.modo = ctx.estado.gravando ? 'gravando' : ctx.pendente ? 'medindo' : 'livre';
  variante.pintar(palco, ctx);
}

function nivel({ tocando, gravando }) {
  if (gravando) return som.nivelDoMicrofone();
  return tocando ? som.nivelDaSaida() : 0;
}

function animar() {
  const { tocando, gravando } = nucleo.estado;
  const ativa = palavraNoTempo(tocando, nucleo.frase(), som.posicao());
  for (const el of palco.querySelectorAll('[data-i]')) el.classList.toggle('soando', Number(el.dataset.i) === ativa);
  document.documentElement.style.setProperty('--nivel', Math.min(1, nivel(nucleo.estado) * 6).toFixed(3));
  const desde = gravando?.desde ?? nucleo.pendente()?.desde;
  for (const el of palco.querySelectorAll('[data-relogio]')) el.textContent = desde ? relogio(performance.now() - desde) : '';
}

function quadro() {
  if (nucleo.estado.dados) animar();
  requestAnimationFrame(quadro);
}

function aoClicar(evento) {
  const alvo = evento.target.closest('[data-acao]');
  if (!alvo) return;
  alvo.blur();
  ACOES[alvo.dataset.acao]?.(alvo);
}

function palavraDe(evento) {
  const alvo = evento.target.closest('[data-i]');
  return alvo ? Number(alvo.dataset.i) : null;
}

function aoApertar(evento) {
  const i = palavraDe(evento);
  if (i === null || evento.button !== 0) return;
  evento.preventDefault();
  arrasto = i;
  nucleo.selecionar(i, i);
}

function aoPassar(evento) {
  const i = palavraDe(evento);
  if (arrasto !== null && i !== null) nucleo.selecionar(arrasto, i);
}

function aoSoltar() {
  if (arrasto === null) return;
  arrasto = null;
  nucleo.ouvirModelo();
}

function foraDoTreino(evento) {
  return Boolean(evento.target.closest('input, textarea, [contenteditable]')) || evento.ctrlKey || evento.metaKey || evento.altKey;
}

function aoTeclar(evento) {
  if (foraDoTreino(evento)) return;
  const espaco = evento.code === 'Space';
  const acao = espaco ? () => evento.repeat || nucleo.alternarGravacao() : TECLAS[evento.key.length === 1 ? evento.key.toLowerCase() : evento.key];
  if (!acao) return;
  evento.preventDefault();
  acao(evento);
}

function barra() {
  const el = document.getElementById('prototipo');
  el.innerHTML = `<button data-acao="variante" data-passo="-1" aria-label="variante anterior">←</button>
    <span><b>${chave.toUpperCase()}</b> ${VARIANTES[chave].nome}</span>
    <button data-acao="variante" data-passo="1" aria-label="próxima variante">→</button>
    <a href="/voto">votar</a>`;
  el.addEventListener('click', aoClicar);
}

async function iniciar() {
  document.documentElement.dataset.variante = chave;
  const url = new URL(location.href);
  url.searchParams.set('variant', chave);
  history.replaceState(null, '', url);
  document.getElementById('estilo').href = `/web/${chave}.css`;
  barra();
  variante = await VARIANTES[chave].modulo();
  nucleo.assinar(pintar);
  palco.addEventListener('click', aoClicar);
  palco.addEventListener('mousedown', aoApertar);
  palco.addEventListener('mouseover', aoPassar);
  document.addEventListener('mouseup', aoSoltar);
  document.addEventListener('keydown', aoTeclar);
  globalThis.addEventListener('resize', pintar);
  await nucleo.iniciar();
  await document.fonts.ready;
  pintar();
  requestAnimationFrame(quadro);
  globalThis.treino = { nucleo, som };
}

iniciar().catch(erro => {
  palco.textContent = `A página não abriu: ${erro.message}`;
});

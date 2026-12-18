import * as pauta from './a.mjs';
import * as escuta from './escuta.mjs';
import { linhasDeDivergencia } from './marcas.mjs';
import * as nucleo from './nucleo.mjs';
import { leitura, palavrasParaVer, relogio } from './partes.mjs';
import * as som from './som.mjs';

const { document, requestAnimationFrame, performance } = globalThis;

const ACOES = {
  modelo: () => escuta.ouvir('modelo'), voce: () => escuta.ouvir('voce'), dois: () => escuta.ouvir('dois'),
  juntos: () => escuta.ouvir('juntos'), gravar: () => nucleo.alternarGravacao(), limpar: () => nucleo.limparSelecao(),
  parar: () => nucleo.pararSom(), frase: alvo => nucleo.irPara(alvo.dataset.id), escolher: alvo => nucleo.irPara(alvo.dataset.id, 'frase'),
  escopo: alvo => nucleo.irPara(nucleo.estado.atual, alvo.dataset.escopo), alternar: () => nucleo.alternarEscopo(),
  tentativa: alvo => nucleo.fixar(alvo.dataset.id), anterior: () => nucleo.passo(-1), proxima: () => nucleo.passo(1),
  palavra: alvo => escolherPalavra(alvo),
};
const TECLAS = {
  Enter: ACOES.modelo, m: ACOES.modelo, v: ACOES.voce, d: ACOES.dois, s: ACOES.juntos, t: ACOES.alternar,
  ArrowUp: ACOES.anterior, ArrowDown: ACOES.proxima, Escape: sair,
  ArrowLeft: evento => andar(-1, evento.shiftKey), ArrowRight: evento => andar(1, evento.shiftKey),
};

const palco = document.getElementById('palco');
let arrasto = null;

function sair() {
  if (nucleo.estado.tocando) nucleo.pararSom();
  else nucleo.limparSelecao();
}

function escolherPalavra(alvo) {
  const i = Number(alvo.dataset.de);
  nucleo.selecionar(alvo.dataset.id, i, i);
  escuta.ouvir(escuta.temVoz() ? 'juntos' : 'modelo');
}

function andar(passo, estender) {
  const { id, palavras } = nucleo.frase();
  const total = palavras.length;
  const atual = nucleo.estado.selecao;
  if (!atual) return nucleo.selecionar(id, passo > 0 ? 0 : total - 1, passo > 0 ? 0 : total - 1);
  if (estender) return nucleo.selecionar(id, atual.de, Math.min(total - 1, Math.max(atual.de, atual.ate - 1 + passo)));
  const de = Math.min(total - 1, Math.max(0, atual.de + passo));
  return nucleo.selecionar(id, de, de);
}

function linhaDe(alvo) {
  const { estado } = nucleo;
  const faixa = nucleo.faixaDe(alvo);
  const tentativa = nucleo.leituraDe(alvo);
  const ativa = alvo.id === estado.atual;
  const palavras = palavrasParaVer(alvo, tentativa, faixa);
  const medidas = [...leitura(alvo, tentativa, estado.dados, faixa), ...linhasDeDivergencia(palavras, tentativa, estado.dados)];
  return { frase: alvo, faixa, tentativa, ativa, palavras, leitura: medidas, trecho: ativa && estado.selecao !== null };
}

function contexto() {
  const { estado } = nucleo;
  const linhas = nucleo.linhas().map(linhaDe);
  return {
    estado, linhas, frase: nucleo.frase(), atual: linhas.find(linha => linha.ativa), emPonto: nucleo.emPonto(),
    pontoInteiro: nucleo.pontoInteiro(), inteira: nucleo.inteira(), pendente: nucleo.pendente(), opcoes: nucleo.opcoes(),
    temVoz: escuta.temVoz(), feitas: new Set(estado.leituras.map(l => l.frase)),
    avisoDoPonto: nucleo.tentativasDoPonto().find(t => linhas.some(linha => linha.tentativa?.doPonto === t.id))?.aviso ?? '',
  };
}

function pintar() {
  if (!nucleo.estado.dados) return;
  const ctx = contexto();
  document.documentElement.dataset.modo = ctx.estado.gravando ? 'gravando' : ctx.pendente ? 'medindo' : 'livre';
  document.documentElement.dataset.ouvindo = ctx.estado.tocando?.modo ?? '';
  pauta.pintar(palco, ctx);
}

function nivel({ tocando, gravando }) {
  if (gravando) return som.nivel('microfone');
  return tocando ? som.nivel('saida') : 0;
}

function animar() {
  const { gravando } = nucleo.estado;
  pauta.animar(palco, escuta.cursores());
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
  return alvo ? { id: alvo.closest('[data-frase]').dataset.frase, i: Number(alvo.dataset.i) } : null;
}

function aoApertar(evento) {
  const palavra = palavraDe(evento);
  if (palavra === null || evento.button !== 0) return;
  evento.preventDefault();
  arrasto = palavra;
  nucleo.selecionar(palavra.id, palavra.i, palavra.i);
}

function aoPassar(evento) {
  const palavra = palavraDe(evento);
  if (arrasto !== null && palavra !== null && palavra.id === arrasto.id) nucleo.selecionar(arrasto.id, arrasto.i, palavra.i);
}

function aoSoltar() {
  if (arrasto === null) return;
  arrasto = null;
  escuta.ouvir('modelo');
}

function aoAjustar(evento) {
  const alvo = evento.target;
  if (alvo.dataset.volume) {
    nucleo.ajustarMistura({ [alvo.dataset.volume]: Number(alvo.value) / 100 });
    alvo.nextElementSibling.textContent = `${alvo.value}%`;
  }
  if ('separar' in alvo.dataset) nucleo.ajustarMistura({ separar: alvo.checked });
  if (evento.type === 'change') alvo.blur();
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

async function iniciar() {
  nucleo.assinar(pintar);
  palco.addEventListener('click', aoClicar);
  palco.addEventListener('mousedown', aoApertar);
  palco.addEventListener('mouseover', aoPassar);
  palco.addEventListener('input', aoAjustar);
  palco.addEventListener('change', aoAjustar);
  document.addEventListener('mouseup', aoSoltar);
  document.addEventListener('keydown', aoTeclar);
  globalThis.addEventListener('resize', pintar);
  await nucleo.iniciar();
  await document.fonts.ready;
  pintar();
  requestAnimationFrame(quadro);
  globalThis.treino = { nucleo, som, escuta };
}

iniciar().catch(erro => {
  palco.textContent = `A página não abriu: ${erro.message}`;
});

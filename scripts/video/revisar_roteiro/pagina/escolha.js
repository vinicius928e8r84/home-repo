var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var ESPERA_DA_SELECAO_MS = 250;
var FOLGA = 10;
var atual = null;
var tipoAberto = null;
var rascunho = null;
var espera = null;
var apertado = false;

function cenaInteira() {
  return atual && !atual.pedacos.length;
}

function lugarDoMenu() {
  const menu = R.el('menu');
  if (R.estreita()) {
    menu.style.cssText = '';
    return;
  }
  const alvo = cenaInteira() ? R.el('cena-' + atual.cena).querySelector('header') : R.faixaDe(atual.pedacos[atual.pedacos.length - 1]);
  const caixa = alvo.getBoundingClientRect();
  const largura = R.el('roteiro').getBoundingClientRect();
  const esquerda = Math.max(largura.left, Math.min(caixa.left, largura.right - menu.offsetWidth - FOLGA));
  menu.style.left = esquerda + globalThis.scrollX + 'px';
  menu.style.top = caixa.bottom + globalThis.scrollY + FOLGA + 'px';
}

function subirSeCobre() {
  if (!R.estreita() || cenaInteira()) return;
  const caixa = R.faixaDe(atual.pedacos[atual.pedacos.length - 1]).getBoundingClientRect();
  const sobra = caixa.bottom + FOLGA - R.el('menu').getBoundingClientRect().top;
  if (sobra > 0) globalThis.scrollBy({ top: sobra });
}

function mostrar() {
  R.realcar('escolha', atual.pedacos);
  R.el('menu').hidden = false;
  R.el('mais').hidden = !atual.pedacos.length;
  lugarDoMenu();
  subirSeCobre();
}

function escolher(pedacos, cena) {
  fecharEscrita();
  atual = { pedacos, cena };
  mostrar();
  R.avisar('escolheu', pedacos);
}

function fecharEscrita() {
  tipoAberto = null;
  rascunho = null;
  R.el('escrever').hidden = true;
  R.el('escrito').value = '';
  doc.querySelectorAll('#tipos [data-tipo]').forEach((b) => b.setAttribute('aria-pressed', 'false'));
}

function guardarOEscrito() {
  const texto = R.el('escrito').value;
  const vazio = !texto.trim() || texto.trim() === trechoDe(atual.pedacos);
  if (vazio && rascunho) {
    R.notas.apagar(rascunho);
    rascunho = null;
  } else if (rascunho) {
    R.notas.escrever(rascunho, texto);
    R.avisar('mudou');
  } else if (!vazio) {
    rascunho = R.notas.criar(tipoAberto, atual.pedacos, atual.cena, texto).id;
  }
}

function aoEscrever() {
  crescer(R.el('escrito'));
  if (atual && tipoAberto) guardarOEscrito();
}

function fechar() {
  if (!atual) return;
  fecharEscrita();
  atual = null;
  R.el('menu').hidden = true;
  R.realcar('escolha', []);
}

function trechoDe(pedacos) {
  return pedacos.map((p) => p.texto).join(' ');
}

function abrirEscrita(tipo) {
  if (tipo === tipoAberto) {
    R.el('escrito').focus({ preventScroll: true });
    return;
  }
  fecharEscrita();
  tipoAberto = tipo;
  doc.querySelectorAll('#tipos [data-tipo]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.tipo === tipo)));
  const caixa = R.el('escrito');
  R.el('escrever').hidden = false;
  caixa.value = tipo === 'diria' ? trechoDe(atual.pedacos) : '';
  caixa.setAttribute('aria-label', R.tipo(tipo).nome);
  caixa.focus({ preventScroll: true });
  if (caixa.value) caixa.select();
  crescer(caixa);
  mostrar();
}

function crescer(caixa) {
  caixa.style.height = 'auto';
  caixa.style.height = caixa.scrollHeight + 2 + 'px';
}

function anotar(tipo) {
  if (!atual) return;
  if (R.tipo(tipo).escreve) {
    abrirEscrita(tipo);
    return;
  }
  const { pedacos, cena } = atual;
  fechar();
  limparSelecao();
  R.notas.criar(tipo, pedacos, cena, '');
}

function salvar() {
  fechar();
  limparSelecao();
}

function limparSelecao() {
  globalThis.getSelection().removeAllRanges();
}

function vizinha(id, passo) {
  const iguais = R.unidades().filter((u) => u.offsetParent && u.dataset.u.endsWith(id.slice(-3)));
  return iguais[iguais.indexOf(R.unidade(id)) + passo] || null;
}

function estender(passo) {
  if (!atual || !atual.pedacos.length) return;
  const ultima = atual.pedacos[atual.pedacos.length - 1];
  if (passo < 0) {
    if (atual.pedacos.length > 1) escolher(atual.pedacos.slice(0, -1), atual.cena);
    return;
  }
  const proxima = vizinha(ultima.u, 1);
  if (!proxima) return;
  const inteiras = atual.pedacos.map((p, i) => (i === 0 ? R.pedaco(R.unidade(p.u), p.de) : R.pedaco(R.unidade(p.u))));
  escolher([...inteiras, R.pedaco(proxima)], atual.cena);
}

function escolherUnidade(unidade) {
  escolher([R.pedaco(unidade)], R.cenaDe(unidade.dataset.u));
}

function primeiraDaTela() {
  return R.unidades().find((u) => u.offsetParent && u.matches('.fala [lang=en], .ponte [lang=en]') && u.getBoundingClientRect().top > R.el('trilha').getBoundingClientRect().bottom);
}

function andar(passo) {
  const base = atual && atual.pedacos.length ? atual.pedacos[passo > 0 ? atual.pedacos.length - 1 : 0].u : null;
  const proxima = base ? vizinha(base, passo) : primeiraDaTela();
  if (!proxima) return;
  limparSelecao();
  proxima.scrollIntoView({ block: 'center' });
  escolherUnidade(proxima);
}

function lerSelecao() {
  const selecao = globalThis.getSelection();
  if (apertado || !selecao.rangeCount || selecao.isCollapsed) return;
  if (doc.activeElement && doc.activeElement.matches('textarea')) return;
  const pedacos = R.pedacosDaFaixa(selecao.getRangeAt(0));
  if (pedacos.length) escolher(pedacos, R.cenaDe(pedacos[0].u));
}

function agendar() {
  globalThis.clearTimeout(espera);
  espera = globalThis.setTimeout(lerSelecao, ESPERA_DA_SELECAO_MS);
}

function aoClicarNoRoteiro(evento) {
  if (!globalThis.getSelection().isCollapsed) return;
  const unidade = evento.target.closest('.un');
  if (!unidade) {
    if (!evento.target.closest('button, summary')) fechar();
    return;
  }
  if (evento.shiftKey && atual && atual.pedacos.length) escolherAte(unidade);
  else escolherUnidade(unidade);
}

function escolherAte(unidade) {
  const primeira = R.unidade(atual.pedacos[0].u);
  const faixa = doc.createRange();
  const antes = primeira.compareDocumentPosition(unidade) & globalThis.Node.DOCUMENT_POSITION_FOLLOWING;
  faixa.setStartBefore(antes ? primeira : unidade);
  faixa.setEndAfter(antes ? unidade : primeira);
  const pedacos = R.pedacosDaFaixa(faixa).filter((p) => p.u.slice(-2) === primeira.dataset.u.slice(-2));
  escolher(pedacos, R.cenaDe(pedacos[0].u));
}

function montarTipos() {
  R.TIPOS.forEach((tipo, i) => {
    const botao = R.botao('', tipo.nome, () => anotar(tipo.id));
    botao.dataset.tipo = tipo.id;
    botao.prepend(R.criar('kbd', '', String(i + 1)));
    R.el('tipos').append(botao);
  });
  const mais = R.botao('', '+ frase', () => estender(1));
  mais.id = 'mais';
  R.el('tipos').append(mais);
}

function aoTeclarNaEscrita(evento) {
  if (evento.key === 'Enter' && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    salvar();
  }
  if (evento.key === 'Escape') {
    evento.stopPropagation();
    fechar();
  }
}

function comecar() {
  montarTipos();
  doc.addEventListener('selectionchange', agendar);
  doc.addEventListener('pointerdown', (evento) => { apertado = evento.pointerType === 'mouse'; });
  doc.addEventListener('pointerup', () => { apertado = false; agendar(); });
  R.el('menu').addEventListener('pointerdown', (evento) => { if (!evento.target.closest('textarea')) evento.preventDefault(); });
  R.el('roteiro').addEventListener('click', aoClicarNoRoteiro);
  R.el('salvar').addEventListener('click', salvar);
  R.el('escrito').addEventListener('keydown', aoTeclarNaEscrita);
  R.el('escrito').addEventListener('input', aoEscrever);
  ['pointerdown', 'focusin'].forEach((nome) => R.el('painel').addEventListener(nome, fechar));
  globalThis.addEventListener('resize', () => { if (atual) lugarDoMenu(); });
}

R.escolha = { comecar, fechar, anotar, andar, estender, crescer, trecho: trechoDe, cena: (cena) => escolher([], cena.id), atual: () => atual };

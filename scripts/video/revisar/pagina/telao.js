var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var PAGINA_GRANDE = 'cheia.html';
var OLHAR_MS = 500;
var TECLAS_SEM_TELA_INTEIRA = ['f', 'F', 'Escape', 'Shift', 'Control', 'Alt', 'Meta'];
var janela = null;
var vigia = null;
var noTelao = false;
var ultimo = {};
var tocavaAntes = false;
var pediuTelaInteira = false;

function porGrande(sim) {
  doc.querySelector('.app').classList.toggle('grande', sim);
  R.el('tela-cheia-nome').textContent = sim && !(noTelao && !pediuTelaInteira) ? 'Exit full screen' : 'Full screen';
}

function estaGrande() {
  return doc.querySelector('.app').classList.contains('grande');
}

function estadoDoPlayer() {
  return { t: R.player.agora(), versao: R.player.versao(), velocidade: R.player.velocidade() };
}

function retomar(estado) {
  if (estado.velocidade) R.player.porVelocidade(estado.velocidade);
  if (estado.versao) R.player.trocar(estado.versao);
  if (estado.t != null) R.player.ir(estado.t);
  if (estado.rascunho) R.editor.abrir(estado.rascunho);
  if (estado.tocando) R.player.tocarOuPausar();
}

function recolher(estado) {
  globalThis.clearInterval(vigia);
  janela = null;
  R.el('fora').hidden = true;
  retomar(estado);
}

function trazerDeVolta() {
  janela.close();
  recolher(ultimo);
}

function acompanhar(outra) {
  janela = outra;
  ultimo = {};
  R.player.pausar();
  R.editor.fechar();
  R.el('fora').hidden = false;
  vigia = globalThis.setInterval(() => {
    if (janela.closed) recolher(ultimo);
  }, OLHAR_MS);
}

function abrirJanela() {
  const { availWidth, availHeight } = globalThis.screen;
  const estado = { ...estadoDoPlayer(), rascunho: R.editor.levar() };
  const tocava = R.player.tocando();
  const nova = globalThis.open(PAGINA_GRANDE, '_blank', 'popup,left=0,top=0,width=' + availWidth + ',height=' + availHeight);
  if (!nova) return false;
  acompanhar(nova);
  ultimo = estado;
  tocavaAntes = tocava;
  return true;
}

function crescerAqui() {
  porGrande(true);
  R.player.avisar('The browser did not allow the whole screen, so the video fills this page. Press F to go back.');
}

function pedirTelaInteira() {
  pediuTelaInteira = true;
  const app = doc.querySelector('.app');
  return doc.fullscreenEnabled ? app.requestFullscreen() : Promise.reject(new Error('sem tela cheia'));
}

function voltarAoLavish() {
  mandar({ passo: 'voltar', ...estadoDoPlayer(), tocando: R.player.tocando(), rascunho: R.editor.levar() });
  if (!noTelao) return;
  noTelao = false;
  globalThis.close();
}

function alternarNoTelao() {
  if (doc.fullscreenElement) doc.exitFullscreen();
  else if (pediuTelaInteira) voltarAoLavish();
  else pedirTelaInteira().catch(() => porGrande(true));
}

function alternar() {
  if (noTelao) alternarNoTelao();
  else if (doc.fullscreenElement) doc.exitFullscreen();
  else if (estaGrande()) porGrande(false);
  else if (doc.fullscreenEnabled) pedirTelaInteira().catch(crescerAqui);
  else if (globalThis.parent === globalThis || !abrirJanela()) crescerAqui();
}

function ficarSozinha() {
  globalThis.clearInterval(vigia);
  noTelao = false;
  porGrande(false);
  R.player.avisar('The Lavish page was closed. Your notes are still here: press Send notes, copy the text and paste it to the agent.');
}

function lavishFechou() {
  return !globalThis.opener || globalThis.opener.closed;
}

function mandar(parte) {
  if (!noTelao) return;
  if (lavishFechou()) ficarSozinha();
  else globalThis.opener.postMessage({ telao: R.dados.chave, ...parte }, '*');
}

function primeiroGesto(evento) {
  if (!noTelao || pediuTelaInteira || TECLAS_SEM_TELA_INTEIRA.includes(evento.key)) return;
  if (evento.target.closest && evento.target.closest('#tela-cheia')) return;
  const seguirTocando = evento.type === 'pointerup' && R.player.tocando();
  pedirTelaInteira().then(() => {
    if (seguirTocando && !R.editor.aberto() && !R.player.tocando()) R.player.tocarOuPausar();
  }).catch(() => porGrande(true));
}

function entrarNoTelao(estado) {
  noTelao = true;
  porGrande(true);
  R.notas.carregar(estado);
  retomar(estado);
  if (!estado.tocando) R.player.avisar('Click the video or press Space: it plays on the whole screen.');
  R.ouvir('notas', (notas) => mandar({ notas }));
  ['tempo', 'velocidade'].forEach((nome) => R.ouvir(nome, () => mandar(estadoDoPlayer())));
  vigia = globalThis.setInterval(() => {
    if (lavishFechou()) ficarSozinha();
  }, OLHAR_MS);
}

function doTelao(dado) {
  if (dado.passo === 'pronto') {
    janela.postMessage({ telao: R.dados.chave, entrada: { ...ultimo, tocando: tocavaAntes, notas: R.notas.todas() } }, '*');
    return;
  }
  if (dado.notas) R.notas.trocar(dado.notas);
  if (dado.t != null) ultimo = { t: dado.t, versao: dado.versao, velocidade: dado.velocidade };
  if (dado.velocidade && dado.velocidade !== R.player.velocidade()) R.player.escolherVelocidade(dado.velocidade);
  if (dado.passo === 'voltar') recolher(dado);
}

function doLavish(dado) {
  if (dado.entrada && !noTelao) entrarNoTelao(dado.entrada);
}

function daJanela(dado, origem) {
  if (!janela && !dado.passo && !origem.closed) acompanhar(origem);
  if (origem === janela) doTelao(dado);
}

function aoReceber(evento) {
  const dado = evento.data;
  if (!dado || dado.telao !== R.dados.chave) return;
  if (evento.source === globalThis.opener) doLavish(dado);
  else daJanela(dado, evento.source);
}

function aoMudarTelaInteira() {
  const cheia = Boolean(doc.fullscreenElement);
  if (noTelao && !cheia) voltarAoLavish();
  else porGrande(cheia);
}

function sair() {
  if (noTelao && !doc.fullscreenElement) voltarAoLavish();
  else if (estaGrande() && !doc.fullscreenElement) porGrande(false);
}

function ligarTelao() {
  R.el('tela-cheia').addEventListener('click', () => {
    alternar();
    R.el('tela-cheia').blur();
  });
  R.el('trazer').addEventListener('click', trazerDeVolta);
  doc.addEventListener('fullscreenchange', aoMudarTelaInteira);
  ['pointerup', 'keydown'].forEach((nome) => doc.addEventListener(nome, primeiroGesto, true));
  globalThis.addEventListener('message', aoReceber);
  if (globalThis.opener && globalThis.location.pathname.endsWith('/' + PAGINA_GRANDE)) {
    globalThis.opener.postMessage({ telao: R.dados.chave, passo: 'pronto' }, '*');
  }
}

R.telao = { ligar: ligarTelao, alternar, sair, fora: () => janela !== null, trazer: trazerDeVolta };

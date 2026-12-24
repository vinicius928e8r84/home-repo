var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var PEDACO = 1900;
var CAIXAS = 80;
var ESPERA_MS = 250;
var ESPERAS = 20;
var DEPOIS_MS = 300;
var TENTAR_DE_NOVO_MS = 5000;
var MAXIMO_NO_ADEUS = 60000;
var LIMITE_MS = 5000;
var SEM_ABRIR = 'Notas não abriram, tentando';
var relogio = null;
var porSalvar = null;

function armazem() {
  try {
    globalThis.localStorage.getItem(R.dados.chave);
    return globalThis.localStorage;
  } catch {
    return null;
  }
}

function endereco() {
  const { protocol, hostname } = globalThis.location;
  return protocol + '//' + (hostname || '127.0.0.1') + ':' + R.dados.guarda + '/' + R.dados.chave;
}

function caixas() {
  return [...R.el('guarda').querySelectorAll('textarea')];
}

function preparar() {
  for (let i = 0; i < CAIXAS; i += 1) {
    const caixa = R.criar('textarea');
    caixa.name = 'parte-' + String(i).padStart(2, '0');
    caixa.tabIndex = -1;
    R.el('guarda').append(caixa);
  }
}

function abrir(texto) {
  try {
    const lido = JSON.parse(texto);
    return lido && lido.notas && (!lido.chave || lido.chave === R.dados.chave) ? lido : null;
  } catch {
    return null;
  }
}

function naAba(texto) {
  const todas = caixas();
  if (texto.length > PEDACO * todas.length) return false;
  todas.forEach((caixa, i) => { caixa.value = texto.slice(i * PEDACO, (i + 1) * PEDACO); });
  todas[0].dispatchEvent(new globalThis.Event('input', { bubbles: true }));
  return R.temLavish();
}

function noNavegador(texto) {
  try {
    const local = armazem();
    if (local) local.setItem(R.dados.chave, texto);
    return Boolean(local);
  } catch {
    return false;
  }
}

function dizer(texto, perigo) {
  R.el('salvo').textContent = texto;
  R.el('salvo').classList.toggle('perigo', Boolean(perigo));
}

function dizerSemServidor(texto) {
  const aba = naAba(texto);
  if (noNavegador(texto)) dizer('Salvo');
  else dizer(aba ? 'Envie antes de fechar esta aba' : 'Não salvou: envie agora', true);
}

async function noServidor(texto) {
  const pedido = texto ? { method: 'POST', body: texto } : {};
  const resposta = await globalThis.fetch(endereco(), { ...pedido, signal: globalThis.AbortSignal.timeout(LIMITE_MS) });
  if (!resposta.ok) throw new Error('guarda ' + resposta.status);
  return resposta.json();
}

function emTexto(estado) {
  return JSON.stringify({ chave: R.dados.chave, ...estado });
}

async function sincronizar() {
  trazer(await noServidor());
  const texto = emTexto(R.notas.estado());
  porSalvar = texto;
  const junto = await noServidor(texto);
  if (porSalvar === texto) {
    porSalvar = null;
    dizer('Salvo');
  }
  trazer(junto);
}

async function juntar() {
  try {
    await sincronizar();
    return true;
  } catch {
    return false;
  }
}

async function salvarJa() {
  globalThis.clearTimeout(relogio);
  try {
    await sincronizar();
  } catch {
    dizerSemServidor(emTexto(R.notas.estado()));
    globalThis.clearTimeout(relogio);
    relogio = globalThis.setTimeout(() => { if (porSalvar) salvarJa(); }, TENTAR_DE_NOVO_MS);
  }
}

function salvar(estado) {
  porSalvar = emTexto(estado);
  noNavegador(porSalvar);
  naAba(porSalvar);
  if (!R.el('salvo').classList.contains('perigo')) dizer('Salvando');
  globalThis.clearTimeout(relogio);
  relogio = globalThis.setTimeout(salvarJa, DEPOIS_MS);
}

function aoSair() {
  if (!porSalvar) return;
  const keepalive = porSalvar.length < MAXIMO_NO_ADEUS;
  globalThis.fetch(endereco(), { method: 'POST', body: porSalvar, keepalive }).catch(() => null);
}

function trazer(lido) {
  if (R.notas.juntar(lido)) R.avisar('mudou');
}

function esperarAAba(vezes) {
  const lido = abrir(caixas().map((c) => c.value).join(''));
  if (lido) {
    trazer(lido);
    salvar(R.notas.estado());
  } else if (vezes < ESPERAS) globalThis.setTimeout(() => esperarAAba(vezes + 1), ESPERA_MS);
}

async function buscar() {
  try {
    trazer(await noServidor());
    if (R.el('salvo').textContent === SEM_ABRIR) dizer('');
  } catch {
    if (porSalvar) return;
    dizer(SEM_ABRIR, true);
    globalThis.clearTimeout(relogio);
    relogio = globalThis.setTimeout(buscar, TENTAR_DE_NOVO_MS);
  }
}

function comecar() {
  preparar();
  const local = armazem();
  if (local) trazer(abrir(local.getItem(R.dados.chave)));
  esperarAAba(0);
  buscar();
  globalThis.addEventListener('pagehide', aoSair);
  doc.addEventListener('visibilitychange', () => (doc.hidden ? aoSair() : buscar()));
}

R.guarda = { comecar, salvar, juntar };

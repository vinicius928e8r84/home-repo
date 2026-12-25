var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var PEDACO = 1900;
var CAIXAS = 80;
var ESPERA_MS = 250;
var ESPERAS = 20;

var enviado = false;
var velocidadeGuardada = null;
var assentada = false;

function armazem() {
  try {
    const local = globalThis.localStorage;
    local.getItem(R.dados.chave);
    return local;
  } catch {
    return null;
  }
}

function caixasDaGuarda() {
  return [...R.el('guarda').querySelectorAll('textarea')];
}

function prepararGuarda() {
  const guarda = R.el('guarda');
  for (let i = caixasDaGuarda().length; i < CAIXAS; i += 1) {
    const caixa = doc.createElement('textarea');
    caixa.name = 'parte-' + String(i).padStart(2, '0');
    caixa.tabIndex = -1;
    guarda.appendChild(caixa);
  }
}

function escreverNaGuarda(texto) {
  const caixas = caixasDaGuarda();
  if (texto.length > PEDACO * caixas.length) return false;
  caixas.forEach((caixa, i) => {
    caixa.value = texto.slice(i * PEDACO, (i + 1) * PEDACO);
  });
  caixas[0].dispatchEvent(new globalThis.Event('input', { bubbles: true }));
  return true;
}

function estadoDe(texto) {
  if (!texto) return null;
  try {
    const estado = JSON.parse(texto);
    return estado && estado.chave === R.dados.chave && Array.isArray(estado.notas) ? estado : null;
  } catch {
    return null;
  }
}

function persistir(notas) {
  const texto = JSON.stringify({ chave: R.dados.chave, notas, enviado, velocidade: velocidadeGuardada });
  const local = armazem();
  let onde = '';
  try {
    if (local) {
      local.setItem(R.dados.chave, texto);
      onde = 'Saved in this browser';
    }
  } catch {
    onde = '';
  }
  if (escreverNaGuarda(texto) && !onde) onde = R.temLavish() ? 'Saved in this Lavish tab' : '';
  R.avisar('salvo', onde || 'Not saved: copy the notes before closing');
}

function guardar(notas) {
  enviado = false;
  persistir(notas);
}

function marcarEnviado(foi) {
  enviado = Boolean(foi);
  persistir(R.notas.todas());
}

function lembrar(estado) {
  enviado = Boolean(estado && estado.enviado);
}

function guardarVelocidade(valor) {
  velocidadeGuardada = valor;
  if (assentada) persistir(R.notas.todas());
}

function assentar(estado) {
  assentada = true;
  if (velocidadeGuardada != null) persistir(R.notas.todas());
  else if (estado && estado.velocidade) {
    velocidadeGuardada = estado.velocidade;
    R.player.porVelocidade(velocidadeGuardada);
  }
}

function naoEnviadas() {
  return enviado ? 0 : R.notas.contam().length;
}

function lerGuardado() {
  const local = armazem();
  const doLocal = local ? estadoDe(local.getItem(R.dados.chave)) : null;
  return doLocal || estadoDe(caixasDaGuarda().map((c) => c.value).join(''));
}

function esperarRestauro(quandoVier) {
  let vezes = 0;
  const olhar = () => {
    const estado = estadoDe(caixasDaGuarda().map((c) => c.value).join(''));
    if (estado) return quandoVier(estado);
    vezes += 1;
    if (vezes < ESPERAS) globalThis.setTimeout(olhar, ESPERA_MS);
    else quandoVier(null);
    return null;
  };
  globalThis.setTimeout(olhar, ESPERA_MS);
}

R.guarda = { preparar: prepararGuarda, guardar, ler: lerGuardado, esperarRestauro, marcarEnviado, lembrar, naoEnviadas, guardarVelocidade, assentar };

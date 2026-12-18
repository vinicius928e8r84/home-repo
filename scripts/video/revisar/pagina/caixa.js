var R = globalThis.R || (globalThis.R = {});

var arrasto = null;
var MENOR_CAIXA = 0.015;
var CAIXA_VISIVEL_S = 1.5;

function pontoNaTela(evento) {
  const quadro = R.el('camada').getBoundingClientRect();
  return {
    x: R.limitar((evento.clientX - quadro.left) / quadro.width, 0, 1),
    y: R.limitar((evento.clientY - quadro.top) / quadro.height, 0, 1),
  };
}

function caixaEntre(a, b) {
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  const arredondar = (v) => Math.round(v * 10000) / 10000;
  return [x, y, Math.abs(a.x - b.x), Math.abs(a.y - b.y)].map(arredondar);
}

function desenharCaixa(caixa, classe, rotulo) {
  const no = R.criar('div', 'caixa ' + classe);
  no.style.left = caixa[0] * 100 + '%';
  no.style.top = caixa[1] * 100 + '%';
  no.style.width = caixa[2] * 100 + '%';
  no.style.height = caixa[3] * 100 + '%';
  if (rotulo) no.appendChild(R.criar('span', '', rotulo));
  R.el('camada').appendChild(no);
  return no;
}

function notaAparece(nota, t) {
  if (!nota.box || nota.t == null) return false;
  if ((nota.video || 'new') !== R.player.versao()) return false;
  const fim = nota.end != null ? nota.end : nota.t;
  return t >= nota.t - CAIXA_VISIVEL_S && t <= fim + CAIXA_VISIVEL_S;
}

function mostrarCaixas() {
  const camada = R.el('camada');
  camada.querySelectorAll('.caixa:not(.nova)').forEach((no) => no.remove());
  const t = R.player.agora();
  const editando = R.editor.aberto() ? R.editor.rascunho() : null;
  R.notas.todas().forEach((nota, i) => {
    if (editando && nota.id === editando.id) return;
    if (notaAparece(nota, t)) desenharCaixa(nota.box, 'k-' + nota.kind, String(i + 1));
  });
  if (editando && editando.box) desenharCaixa(editando.box, 'editando', 'this note');
}

function comecarArrasto(evento) {
  if (evento.button !== 0) return;
  R.el('camada').setPointerCapture(evento.pointerId);
  arrasto = { de: pontoNaTela(evento), no: null };
}

function moverArrasto(evento) {
  if (!arrasto) return;
  const caixa = caixaEntre(arrasto.de, pontoNaTela(evento));
  if (!arrasto.no && caixa[2] < MENOR_CAIXA && caixa[3] < MENOR_CAIXA) return;
  if (!arrasto.no) {
    R.player.pausar();
    arrasto.no = desenharCaixa(caixa, 'nova', '');
  }
  arrasto.no.style.left = caixa[0] * 100 + '%';
  arrasto.no.style.top = caixa[1] * 100 + '%';
  arrasto.no.style.width = caixa[2] * 100 + '%';
  arrasto.no.style.height = caixa[3] * 100 + '%';
}

function terminarArrasto(evento) {
  if (!arrasto) return;
  const caixa = caixaEntre(arrasto.de, pontoNaTela(evento));
  const desenhou = Boolean(arrasto.no);
  if (arrasto.no) arrasto.no.remove();
  arrasto = null;
  if (!desenhou || (caixa[2] < MENOR_CAIXA && caixa[3] < MENOR_CAIXA)) {
    R.player.tocarOuPausar();
    return;
  }
  if (!R.editor.aberto()) R.editor.abrir(null);
  R.editor.porCaixa(caixa);
}

function ligarCaixa() {
  const camada = R.el('camada');
  camada.addEventListener('pointerdown', comecarArrasto);
  camada.addEventListener('pointermove', moverArrasto);
  camada.addEventListener('pointerup', terminarArrasto);
  camada.addEventListener('pointercancel', () => {
    if (arrasto && arrasto.no) arrasto.no.remove();
    arrasto = null;
  });
  R.ouvir('tempo', mostrarCaixas);
  R.ouvir('notas', mostrarCaixas);
  R.ouvir('rascunho', mostrarCaixas);
  R.ouvir('versao', mostrarCaixas);
}

R.caixa = { ligar: ligarCaixa, mostrar: mostrarCaixas };

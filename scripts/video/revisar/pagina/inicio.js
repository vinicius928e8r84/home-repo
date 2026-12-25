var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var PASSO_S = 1;
var PASSO_LONGO_S = 5;

function escrevendo(evento) {
  const alvo = evento.target;
  return Boolean(alvo && alvo.closest && alvo.closest('textarea, input, select, [contenteditable]'));
}

function teclaDoVideo(evento) {
  const passo = evento.shiftKey ? PASSO_LONGO_S : PASSO_S;
  const acoes = {
    ' ': () => R.player.tocarOuPausar(),
    ArrowLeft: () => R.player.ir(R.player.agora() - passo),
    ArrowRight: () => R.player.ir(R.player.agora() + passo),
    ',': () => R.player.andarQuadros(-1),
    '.': () => R.player.andarQuadros(1),
    n: () => R.editor.abrir(null),
    N: () => R.editor.abrir(null),
    f: () => R.telao.alternar(),
    F: () => R.telao.alternar(),
    '>': () => R.player.mudarVelocidade(1),
    '<': () => R.player.mudarVelocidade(-1),
    o: () => R.player.trocar(),
    O: () => R.player.trocar(),
    Escape: () => (R.editor.aberto() ? R.editor.fechar() : R.telao.sair()),
  };
  return acoes[evento.key] || null;
}

function noBotao(evento) {
  const alvo = evento.target;
  return Boolean(alvo && alvo.closest && alvo.closest('button, [role=button]'));
}

function ignorarTecla(evento) {
  if (evento.ctrlKey || evento.metaKey || evento.altKey || escrevendo(evento)) return true;
  return (evento.key === ' ' || evento.key === 'Enter') && noBotao(evento);
}

function aoTeclar(evento) {
  if (ignorarTecla(evento)) return;
  if (R.telao.fora()) {
    if (['f', 'F', 'Escape'].includes(evento.key)) R.telao.trazer();
    return;
  }
  const acao = teclaDoVideo(evento);
  if (!acao) return;
  evento.preventDefault();
  acao();
}

function mostrarPendentes() {
  const quantas = R.guarda.naoEnviadas();
  const aviso = R.el('nao-enviadas');
  aviso.hidden = quantas === 0;
  aviso.textContent = quantas + (quantas === 1 ? ' note not sent' : ' notes not sent');
}

function mostrarSalvo(texto) {
  R.el('salvo').textContent = texto;
}

function mostrarMeta() {
  const video = R.dados.video;
  const partes = [R.horaCurta(video.duracao), video.quadros + ' frames', video.fps + ' fps', R.dados.palavras.length + ' words'];
  R.el('meta').textContent = partes.join(' · ');
}

function carregarNotas() {
  const guardado = R.guarda.ler();
  R.guarda.lembrar(guardado);
  R.notas.carregar(guardado);
  mostrarSalvo(guardado && guardado.notas.length ? 'Your notes are back' : '');
  if (guardado) {
    R.guarda.assentar(guardado);
    return;
  }
  R.guarda.esperarRestauro((estado) => {
    if (estado && !R.notas.mexida()) {
      R.guarda.lembrar(estado);
      R.notas.carregar(estado);
      mostrarSalvo(estado.notas.length ? 'Your notes are back' : '');
    }
    R.guarda.assentar(estado);
  });
}

function comecar() {
  R.guarda.preparar();
  mostrarMeta();
  R.player.ligar();
  R.fala.ligar();
  R.caixa.ligar();
  R.editor.ligar();
  R.lista.ligar();
  R.levadas.ligar();
  R.envio.ligar();
  R.telao.ligar();
  R.ouvir('salvo', mostrarSalvo);
  doc.addEventListener('keydown', aoTeclar);
  R.ouvir('enviado', R.guarda.marcarEnviado);
  R.ouvir('enviado', mostrarPendentes);
  R.ouvir('notas', mostrarPendentes);
  carregarNotas();
}

comecar();

var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

function trocarPortugues() {
  const sem = doc.body.classList.toggle('sem-portugues');
  R.el('portugues').setAttribute('aria-pressed', String(!sem));
}

function aprovarAqui() {
  const atual = R.escolha.atual();
  R.cenas.aprovar(atual ? R.cena(atual.cena) : R.cenas.naTela());
}

function acaoDaTecla(evento) {
  const tipo = R.TIPOS[Number(evento.key) - 1];
  if (tipo) return R.escolha.atual() ? () => R.escolha.anotar(tipo.id) : null;
  return {
    ArrowDown: () => (evento.shiftKey ? R.escolha.estender(1) : R.escolha.andar(1)),
    ArrowUp: () => (evento.shiftKey ? R.escolha.estender(-1) : R.escolha.andar(-1)),
    a: aprovarAqui,
    p: trocarPortugues,
    escape: R.escolha.descartar,
  }[evento.key.length === 1 || evento.key === 'Escape' ? evento.key.toLowerCase() : evento.key] || null;
}

function aoTeclar(evento) {
  if (evento.ctrlKey || evento.metaKey || evento.altKey || evento.target.closest('textarea')) return;
  const acao = acaoDaTecla(evento);
  if (!acao) return;
  evento.preventDefault();
  acao();
}

R.cenas.comecar();
R.escolha.comecar();
R.lista.comecar();
R.envio.comecar();
R.el('portugues').addEventListener('click', trocarPortugues);
doc.addEventListener('keydown', aoTeclar);
R.guarda.comecar();

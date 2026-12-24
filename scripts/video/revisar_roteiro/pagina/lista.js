var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var RECADO_MS = 6000;
var relogioDoRecado = null;
var apagada = null;

function quantas(n) {
  return n === 1 ? '1 nota' : n + ' notas';
}

function irAoTrecho(nota) {
  const ancora = R.notas.ancora(nota);
  if (!ancora) return;
  const cena = R.cena(R.notas.cenaDaNota(nota));
  R.el('painel').classList.remove('aberto');
  R.cenas.abrir(cena, true);
  if (!ancora.length) {
    R.cenas.irPara(cena.id);
    return;
  }
  R.unidade(ancora[0].u).scrollIntoView({ block: 'center' });
  acender([nota.id]);
}

function acender(ids) {
  doc.querySelectorAll('#notas li').forEach((li) => {
    const aceso = ids.includes(li.dataset.nota);
    li.classList.toggle('acesa', aceso);
    if (aceso && !R.estreita()) li.scrollIntoView({ block: 'nearest' });
  });
}

function recado(texto) {
  R.el('recado-texto').textContent = texto;
  R.el('desfazer').hidden = !apagada;
  R.el('recado').hidden = false;
  globalThis.clearTimeout(relogioDoRecado);
  relogioDoRecado = globalThis.setTimeout(() => { R.el('recado').hidden = true; }, RECADO_MS);
}

function apagar(nota) {
  apagada = nota.id;
  R.notas.apagar(nota.id);
  recado('Nota apagada.');
}

function campoDeTexto(nota) {
  const campo = R.criar('textarea');
  campo.rows = 1;
  campo.value = nota.texto;
  campo.placeholder = 'Comentário';
  campo.setAttribute('aria-label', 'Comentário da nota');
  campo.addEventListener('input', () => {
    R.notas.escrever(nota.id, campo.value);
    R.escolha.crescer(campo);
  });
  campo.addEventListener('keydown', (evento) => {
    if (evento.key === 'Escape' || (evento.key === 'Enter' && !evento.shiftKey)) {
      evento.preventDefault();
      campo.blur();
    }
  });
  return campo;
}

function montarNota(nota) {
  const no = R.criar('li');
  no.dataset.nota = nota.id;
  const topo = R.criar('div', 'de', R.tipo(nota.tipo).nome);
  topo.append(R.botao('apagar', 'Apagar', () => apagar(nota)));
  const trecho = R.botao('trecho', '', () => irAoTrecho(nota));
  trecho.append(R.criar('span', '', nota.pedacos.length ? '“' + R.escolha.trecho(nota.pedacos) + '”' : 'Cena: ' + nota.titulo));
  no.append(topo, trecho);
  if (!R.notas.ancora(nota)) no.append(R.criar('p', 'alerta', 'Este trecho mudou no roteiro. A nota continua valendo e vai no envio.'));
  no.append(campoDeTexto(nota));
  return no;
}

function pintarMarcas(notas) {
  const pedacos = notas.flatMap((n) => R.notas.ancora(n) || []);
  R.realcar('anotado', pedacos);
  doc.querySelectorAll('.marcada').forEach((u) => u.classList.remove('marcada'));
  doc.querySelectorAll('.com-nota').forEach((i) => i.classList.remove('com-nota'));
  if (globalThis.CSS && globalThis.CSS.highlights) return;
  pedacos.map((p) => R.unidade(p.u)).forEach((u) => {
    u.classList.add('marcada');
    u.closest('.item').classList.add('com-nota');
  });
}

function atualizarEnvio() {
  R.el('enviar').disabled = !R.notas.pendente();
  R.el('enviar').textContent = R.notas.pendente() || !R.notas.estado().enviado ? 'Enviar' : 'Enviado';
}

function atualizar() {
  const notas = R.notas.todas();
  pintarMarcas(notas);
  R.el('conta').textContent = quantas(notas.length);
  R.el('abrir-painel').textContent = quantas(notas.length);
  atualizarEnvio();
  if (doc.activeElement && doc.activeElement.closest('#notas')) {
    if (doc.activeElement.matches('textarea')) return;
  }
  R.el('notas').replaceChildren(...notas.map(montarNota));
  doc.querySelectorAll('#notas textarea').forEach(R.escolha.crescer);
}

function notasNoTrecho(pedacos) {
  const cobre = (a, b) => a.u === b.u && a.de < b.ate && b.de < a.ate;
  return R.notas.todas().filter((n) => (R.notas.ancora(n) || []).some((a) => pedacos.some((p) => cobre(a, p)))).map((n) => n.id);
}

function comecar() {
  R.ouvir('mudou', atualizar);
  R.ouvir('pendencia', atualizarEnvio);
  R.ouvir('escolheu', (pedacos) => acender(notasNoTrecho(pedacos)));
  R.el('notas').addEventListener('focusout', () => globalThis.setTimeout(atualizar, 0));
  R.el('abrir-painel').addEventListener('click', () => {
    R.escolha.fechar();
    R.el('painel').classList.toggle('aberto');
    doc.querySelectorAll('#notas textarea').forEach(R.escolha.crescer);
  });
  R.el('fechar-painel').addEventListener('click', () => R.el('painel').classList.remove('aberto'));
  R.el('desfazer').addEventListener('click', () => {
    R.notas.voltar(apagada);
    apagada = null;
    R.el('recado').hidden = true;
  });
  atualizar();
}

R.lista = { comecar, recado: (texto) => { apagada = null; recado(texto); } };

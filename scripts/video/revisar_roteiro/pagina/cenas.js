var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var ROTULOS = { tela: 'Tela', fazer: 'Fazer', pedido: 'Pedido ao agente', ponte: 'Ponte' };
var FALADAS = ['fala', 'ponte'];
var abertas = new Map();

function unidade(item, lingua) {
  const no = R.criar('span', 'un');
  no.lang = lingua === 'en' ? 'en' : 'pt-BR';
  no.dataset.u = item.id + '.' + lingua;
  return R.pintar(no, item[lingua]);
}

function velhas(item) {
  return item.antes.map((v) => R.pintar(R.criar('p', 'velha'), v.en || v.pt));
}

function classesDoItem(item, falada, cena) {
  const mostra = item.mudou && !(falada && cena.reescrita);
  return ['item', item.escolhido ? 'escolhido' : '', mostra ? 'mudou' : ''].filter(Boolean).join(' ');
}

function montarItem(item, falada, cena) {
  const no = R.criar('div', classesDoItem(item, falada, cena));
  if (item.antes && !(falada && cena.reescrita)) no.append(...velhas(item));
  ['en', 'pt'].forEach((lingua) => { if (item[lingua]) no.append(unidade(item, lingua)); });
  return item.escolhido_inicio ? [R.criar('p', 'selo', 'Você escolheu'), no] : [no];
}

function montarParte(parte, cena) {
  const no = R.criar('div', 'parte ' + parte.tipo);
  if (ROTULOS[parte.tipo]) no.append(R.criar('p', 'rotulo', ROTULOS[parte.tipo]));
  parte.itens.forEach((item) => no.append(...montarItem(item, FALADAS.includes(parte.tipo), cena)));
  return no;
}

function montarAntes(titulo, frases) {
  const caixa = R.criar('details', 'antes');
  caixa.append(R.criar('summary', '', titulo));
  frases.forEach((frase) => {
    const p = R.pintar(R.criar('p'), frase.en);
    if (frase.pt) p.append(R.pintar(R.criar('span', 'pt'), frase.pt));
    caixa.append(p);
  });
  return caixa;
}

function montarPedido(pedido) {
  const no = R.criar('li');
  const alvo = pedido.trecho ? '“' + pedido.trecho + '”' : pedido.titulo;
  no.append(R.criar('div', '', alvo), R.criar('b', '', R.tipo(pedido.tipo).nome + (pedido.texto ? ': ' + pedido.texto : '')));
  no.append(R.criar('div', pedido.feito ? '' : 'falta', pedido.feito || 'O escritor não respondeu a esta nota.'));
  if (pedido.igual) no.append(R.criar('div', 'falta', 'O trecho continua igual.'));
  return no;
}

function montarPedidos(pedidos) {
  const lista = R.criar('ul', 'pedidos');
  lista.append(...pedidos.map(montarPedido));
  return lista;
}

function cabecalho(cena) {
  const topo = R.criar('header');
  const nome = R.botao('nome', cena.en, () => abrirCena(cena, !estaAberta(cena)));
  if (cena.pt) nome.append(R.criar('small', '', cena.pt));
  const tempo = R.criar('span', 'tempo', R.tempo(cena.segundos));
  tempo.title = 'Tempo estimado de fala';
  topo.append(nome, tempo, R.botao('anotar', 'Anotar cena', () => R.escolha.cena(cena)), R.botao('aprovar', 'Aprovar', () => aprovar(cena)));
  return topo;
}

function montarCena(cena) {
  const no = R.criar('section', 'cena');
  no.id = 'cena-' + cena.id;
  const corpo = R.criar('div', 'corpo');
  const pedidos = R.dados.pedidos.filter((p) => p.cena === cena.id);
  corpo.append(R.criar('p', 'alerta', 'Mudou depois que você aprovou.'));
  if (pedidos.length) corpo.append(montarPedidos(pedidos));
  if (cena.antes) corpo.append(montarAntes('Antes', cena.antes));
  if (cena.estado === 'nova') corpo.append(R.criar('p', 'selo', 'Cena nova'));
  corpo.append(...cena.partes.map((parte) => montarParte(parte, cena)));
  no.append(cabecalho(cena), corpo);
  return no;
}

function semMudanca(cena) {
  return cena.estado === 'igual' && !R.dados.pedidos.some((p) => p.cena === cena.id);
}

function estaAberta(cena) {
  if (abertas.has(cena.id)) return abertas.get(cena.id);
  return !R.notas.aprovada(cena) && !semMudanca(cena);
}

function abrirCena(cena, aberta) {
  abertas.set(cena.id, aberta);
  atualizar();
}

function irPara(id) {
  R.el('cena-' + id).scrollIntoView({ block: 'start' });
}

function aprovar(cena) {
  const ok = !R.notas.aprovada(cena);
  R.escolha.fechar();
  abertas.set(cena.id, !ok);
  R.notas.aprovar(cena, ok);
  if (!ok) return;
  const depois = R.dados.cenas.slice(R.dados.cenas.indexOf(cena) + 1).find((c) => !R.notas.aprovada(c));
  irPara((depois || cena).id);
}

function atualizarCena(cena, anotadas) {
  const no = R.el('cena-' + cena.id);
  const ok = R.notas.aprovada(cena);
  no.classList.toggle('aprovada', ok);
  no.classList.toggle('fechada', !estaAberta(cena));
  no.querySelector('.nome').setAttribute('aria-expanded', estaAberta(cena));
  no.querySelector('.aprovar').textContent = ok ? '✓ Aprovada' : 'Aprovar';
  no.querySelector('.alerta').hidden = !R.notas.mudouAprovada(cena);
  const marca = doc.querySelector('#trilha [data-cena="' + cena.id + '"]');
  marca.classList.toggle('aprovada', ok);
  marca.classList.toggle('anotada', anotadas.has(cena.id));
}

function atualizar() {
  const anotadas = new Set(R.notas.todas().map(R.notas.cenaDaNota));
  R.dados.cenas.forEach((cena) => atualizarCena(cena, anotadas));
  const prontas = R.dados.cenas.filter(R.notas.aprovada).length;
  const total = Math.round(R.dados.cenas.reduce((soma, c) => soma + c.segundos, 0) / 60);
  R.el('progresso').textContent = prontas + ' de ' + R.dados.cenas.length + ' cenas · ' + total + ' min';
}

function montarTrilha(bloco) {
  const grupo = R.criar('span');
  bloco.cenas.map(R.cena).forEach((cena) => {
    const marca = R.botao('', '', () => irPara(cena.id));
    marca.dataset.cena = cena.id;
    marca.title = cena.en;
    marca.setAttribute('aria-label', cena.en);
    grupo.append(marca);
  });
  R.el('trilha').append(grupo);
}

function minutosDe(bloco) {
  return Math.max(1, Math.round(bloco.cenas.reduce((soma, id) => soma + R.cena(id).segundos, 0) / 60));
}

function cenaNaTela() {
  const meio = globalThis.innerHeight / 3;
  return R.dados.cenas.findLast((c) => R.el('cena-' + c.id).getBoundingClientRect().top < meio) || R.dados.cenas[0];
}

function acenderTrilha() {
  const aqui = cenaNaTela().id;
  doc.querySelectorAll('#trilha button').forEach((b) => b.classList.toggle('aqui', b.dataset.cena === aqui));
}

function comecar() {
  const roteiro = R.el('roteiro');
  const soltos = R.dados.pedidos.filter((p) => !p.cena);
  if (soltos.length) roteiro.append(montarPedidos(soltos));
  R.dados.saiu.forEach((cena) => roteiro.append(montarAntes('Saiu: ' + cena.en, cena.antes)));
  R.dados.blocos.forEach((bloco) => {
    roteiro.append(R.criar('h2', '', bloco.en + (bloco.pt ? ' (' + bloco.pt + ')' : '') + ' · ' + minutosDe(bloco) + ' min'));
    roteiro.append(...bloco.cenas.map((id) => montarCena(R.cena(id))));
    montarTrilha(bloco);
  });
  R.ouvir('mudou', atualizar);
  globalThis.addEventListener('scroll', acenderTrilha, { passive: true });
  atualizar();
  acenderTrilha();
}

R.cenas = { comecar, abrir: abrirCena, aprovar, naTela: cenaNaTela, irPara };

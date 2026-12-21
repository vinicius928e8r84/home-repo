var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var PERTO_S = 2;
var TIPOS_DA_LISTA = ['fix', 'taste', 'praise'];

function metaDaNota(nota) {
  const partes = [];
  if (nota.t != null) partes.push('frame ' + R.quadroDe(nota.t));
  if (nota.end != null) partes.push('until ' + R.horaCurta(nota.end));
  if (nota.box) partes.push('▢ spot');
  if (nota.words) partes.push('“' + nota.words.text + '”');
  if (nota.video === 'old') partes.push('old video');
  return partes.join(' · ');
}

var VEREDITOS = { feito: '✓ fixed, not counted', errado: '✗ still wrong, counted' };

function acoesDaIa(linha, nota) {
  linha.classList.add('ia');
  const estado = nota.veredito === 'ok' ? 'IA · confirmed, counted' : 'IA · confirm or delete';
  const rotulo = R.criar('span', 'nota-de nota-ia', estado);
  const confirmar = R.criar('button', 'btn btn-xs btn-success ia-confirmar', 'Confirm');
  const apagar = R.criar('button', 'btn btn-xs btn-ghost ia-apagar', 'Delete');
  [confirmar, apagar].forEach((botao) => { botao.type = 'button'; });
  confirmar.addEventListener('click', (evento) => { evento.stopPropagation(); R.notas.decidir(nota.id, 'ok'); });
  apagar.addEventListener('click', (evento) => { evento.stopPropagation(); R.notas.tirar(nota.id); R.avisar('apagada', nota); });
  linha.append(rotulo, confirmar, apagar);
}

function linhaDaNota(nota, numero) {
  const linha = R.criar('div', 'nota k-' + nota.kind);
  linha.setAttribute('role', 'button');
  linha.tabIndex = 0;
  linha.dataset.id = nota.id;
  linha.appendChild(R.criar('span', 'nota-hora', nota.t == null ? '#' + numero : R.horaCurta(nota.t)));
  linha.appendChild(R.criar('span', 'nota-texto', nota.text));
  const editar = R.criar('button', 'btn btn-xs btn-ghost nota-editar', 'Edit');
  editar.type = 'button';
  editar.addEventListener('click', (evento) => {
    evento.stopPropagation();
    R.editor.abrir(nota);
  });
  linha.appendChild(editar);
  linha.appendChild(R.criar('span', 'nota-meta', [nota.kind, nota.tipo, nota.origem, metaDaNota(nota)].filter(Boolean).join(' · ')));
  if (nota.de) {
    linha.classList.add('herdada');
    linha.appendChild(R.criar('span', 'nota-de', 'from ' + nota.de + ' — ' + (R.notas.fechada(nota) ? '✓ fixed, measured: ' + nota.medida : VEREDITOS[nota.veredito] || 'still wrong? Click to compare old and new.')));
  }
  if (nota.ia) acoesDaIa(linha, nota);
  linha.addEventListener('click', () => {
    irParaNota(nota);
    linha.blur();
  });
  linha.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter') R.editor.abrir(nota);
  });
  return linha;
}

function irParaNota(nota) {
  if (nota.t == null) {
    R.editor.abrir(nota);
    return;
  }
  R.player.pausar();
  if (R.dados.antes) R.player.trocar(nota.video || 'new');
  R.player.ir(nota.t);
  if (nota.de && nota.antes != null) R.levadas.comparar(nota);
}

function contarTipos(notas) {
  const partes = TIPOS_DA_LISTA.map((tipo) => [tipo, notas.filter((n) => n.kind === tipo).length]).filter((par) => par[1]);
  return notas.length + (partes.length ? ' · ' + partes.map((par) => par[1] + ' ' + par[0]).join(' · ') : '');
}

function desenharConsertadas(fechadas, numeros) {
  const caixa = R.el('consertadas');
  const aberta = caixa.open;
  caixa.textContent = '';
  caixa.hidden = !fechadas.length;
  caixa.appendChild(R.criar('summary', '', 'Fixed (measured) · ' + fechadas.length + ' · not counted'));
  fechadas.forEach((nota) => caixa.appendChild(linhaDaNota(nota, numeros.get(nota.id))));
  caixa.open = aberta;
}

function desenharLista(todas) {
  const lista = R.el('lista');
  lista.textContent = '';
  const notas = todas.filter((n) => !R.notas.fechada(n));
  desenharConsertadas(todas.filter((n) => R.notas.fechada(n)), new Map(todas.map((n, i) => [n.id, i + 1])));
  const comHora = notas.filter((n) => n.t != null);
  const semHora = notas.filter((n) => n.t == null);
  comHora.forEach((nota, i) => lista.appendChild(linhaDaNota(nota, i + 1)));
  if (semHora.length) lista.appendChild(R.criar('div', 'grupo', 'For the whole video'));
  semHora.forEach((nota, i) => lista.appendChild(linhaDaNota(nota, comHora.length + i + 1)));
  if (!notas.length) lista.appendChild(R.criar('p', 'vazio-lista', 'No notes yet. Press N while watching, or drag a box on the video.'));
  const contam = R.notas.contam().length;
  R.el('contagem').textContent = contarTipos(notas) + (contam === notas.length ? '' : ' · ' + contam + ' count');
  R.el('enviar').textContent = contam ? 'Send ' + contam + ' notes' : 'Send notes';
  desenharPinos(comHora);
  R.fala.marcarNotas(todas, R.editor.rascunho());
  marcarPerto(R.player.agora());
}

function desenharPinos(notas) {
  const pinos = R.el('linha-pinos');
  pinos.textContent = '';
  notas.forEach((nota) => {
    const pino = R.criar('div', 'pino k-' + nota.kind);
    pino.style.left = (nota.t / R.player.duracao()) * 100 + '%';
    pino.title = R.horaCurta(nota.t) + ' · ' + nota.text;
    pino.dataset.id = nota.id;
    pino.addEventListener('click', (evento) => {
      evento.stopPropagation();
      irParaNota(nota);
    });
    pinos.appendChild(pino);
  });
}

function desenharCenas() {
  const cenas = R.el('linha-cenas');
  const duracao = R.player.duracao();
  R.dados.cenas.forEach((cena, i) => {
    const fim = i + 1 < R.dados.cenas.length ? R.dados.cenas[i + 1].t : duracao;
    const faixa = R.criar('div', '', cena.n || cena.nome);
    faixa.style.width = ((fim - cena.t) / duracao) * 100 + '%';
    faixa.title = [cena.n, cena.nome].filter(Boolean).join(' · ') + ' · ' + R.horaCurta(cena.t);
    cenas.appendChild(faixa);
  });
}

function notaPerto(nota, t) {
  if (nota.t == null) return false;
  const fim = nota.end != null ? nota.end : nota.t;
  return t >= nota.t - PERTO_S && t <= fim + PERTO_S;
}

function marcarPerto(t) {
  const aberta = R.editor.rascunho();
  R.el('linha-cabeca').style.left = (t / R.player.duracao()) * 100 + '%';
  R.notas.todas().forEach((nota) => {
    const perto = notaPerto(nota, t);
    doc.querySelectorAll('[data-id="' + nota.id + '"]').forEach((no) => {
      no.classList.toggle('perto', perto);
      no.classList.toggle('aberta', Boolean(aberta && aberta.id === nota.id));
    });
  });
}

function tempoDaLinha(evento) {
  const quadro = R.el('linha').getBoundingClientRect();
  return R.limitar((evento.clientX - quadro.left) / quadro.width, 0, 1) * R.player.duracao();
}

function ligarLinha() {
  const linha = R.el('linha');
  const dica = R.criar('div', 'linha-dica');
  dica.hidden = true;
  linha.appendChild(dica);
  linha.addEventListener('click', (evento) => R.player.ir(tempoDaLinha(evento)));
  linha.addEventListener('mousemove', (evento) => {
    const t = tempoDaLinha(evento);
    dica.hidden = false;
    dica.textContent = R.horaCurta(t);
    dica.style.left = (t / R.player.duracao()) * 100 + '%';
  });
  linha.addEventListener('mouseleave', () => { dica.hidden = true; });
}

function ligarLista() {
  desenharCenas();
  ligarLinha();
  R.ouvir('notas', desenharLista);
  R.ouvir('tempo', marcarPerto);
  R.ouvir('rascunho', () => marcarPerto(R.player.agora()));
  R.ouvir('apagada', () => { R.el('desfazer').hidden = false; });
  R.el('desfazer-botao').addEventListener('click', () => {
    R.notas.desfazer();
    R.el('desfazer').hidden = true;
  });
}

R.lista = { ligar: ligarLista, desenhar: desenharLista };

var R = globalThis.R || (globalThis.R = {});

var spans = [];
var palavraAtual = -1;
var rolouEm = 0;
var PAUSA_DA_ROLAGEM_MS = 4000;
var JUNTAR_ATE = 60;

function palavraEm(t) {
  const palavras = R.dados.palavras;
  let baixo = 0;
  let alto = palavras.length - 1;
  let achada = -1;
  while (baixo <= alto) {
    const meio = (baixo + alto) >> 1;
    if (palavras[meio].s <= t + 0.02) {
      achada = meio;
      baixo = meio + 1;
    } else alto = meio - 1;
  }
  return achada;
}

function blocosPorCena() {
  const cenas = R.dados.cenas.length ? R.dados.cenas : [{ t: 0, n: '', nome: '' }];
  const blocos = cenas.map((cena) => ({ cena, palavras: [] }));
  R.dados.palavras.forEach((palavra, i) => {
    let alvo = 0;
    cenas.forEach((cena, k) => {
      if (cena.t <= palavra.s + 0.001) alvo = k;
    });
    blocos[alvo].palavras.push(i);
  });
  return blocos.filter((bloco) => bloco.palavras.length);
}

function desenharFala() {
  const fala = R.el('fala');
  fala.textContent = '';
  spans = [];
  blocosPorCena().forEach((bloco) => {
    const titulo = [bloco.cena.n, bloco.cena.nome].filter(Boolean).join(' · ');
    if (titulo) fala.appendChild(R.criar('h3', '', titulo + '  ' + R.horaCurta(bloco.cena.t)));
    const paragrafo = R.criar('p');
    bloco.palavras.forEach((i) => {
      const span = R.criar('span', 'p', R.dados.palavras[i].w);
      span.dataset.i = String(i);
      spans[i] = span;
      paragrafo.append(span, ' ');
    });
    fala.appendChild(paragrafo);
  });
  if (!spans.length) fala.appendChild(R.criar('p', 'apagado', 'No transcript for this video.'));
}

function rolarAte(span) {
  const fala = R.el('fala');
  if (Date.now() - rolouEm < PAUSA_DA_ROLAGEM_MS) return;
  const topo = span.getBoundingClientRect().top - fala.getBoundingClientRect().top + fala.scrollTop;
  if (topo < fala.scrollTop + 20 || topo > fala.scrollTop + fala.clientHeight - 40) {
    fala.scrollTop = Math.max(0, topo - fala.clientHeight / 3);
  }
}

function marcarAgora(t) {
  const nova = palavraEm(t);
  if (nova === palavraAtual) return;
  const antiga = palavraAtual;
  palavraAtual = nova;
  const de = Math.min(antiga, nova) + 1;
  const ate = Math.max(antiga, nova);
  for (let i = Math.max(0, de); i <= ate; i += 1) if (spans[i]) spans[i].classList.toggle('dita', i <= nova);
  if (spans[antiga]) spans[antiga].classList.remove('agora');
  if (spans[nova]) {
    spans[nova].classList.add('agora');
    rolarAte(spans[nova]);
  }
}

function intervaloDe(palavras) {
  if (!palavras) return null;
  const todas = R.dados.palavras;
  const ini = todas.findIndex((p) => p.s >= palavras.start - 0.02);
  let fim = ini;
  while (fim + 1 < todas.length && todas[fim + 1].s < palavras.end - 0.02) fim += 1;
  return ini < 0 ? null : [ini, fim];
}

function palavrasDoIntervalo(ini, fim) {
  const todas = R.dados.palavras.slice(ini, fim + 1);
  return { start: todas[0].s, end: todas[todas.length - 1].e, text: todas.map((p) => p.w).join(' ') };
}

function marcarNotas(notas, editando) {
  spans.forEach((span) => span && span.classList.remove('marcada', 'presa'));
  notas.forEach((nota) => pintar(intervaloDe(nota.words), 'marcada'));
  if (editando) pintar(intervaloDe(editando.words), 'presa');
}

function pintar(intervalo, classe) {
  if (!intervalo) return;
  for (let i = intervalo[0]; i <= intervalo[1]; i += 1) if (spans[i]) spans[i].classList.add(classe);
}

function novoIntervalo(i, atual) {
  if (!atual || Math.abs(i - atual[0]) > JUNTAR_ATE) return [i, i];
  const dentro = i >= atual[0] && i <= atual[1];
  if (dentro && atual[0] === atual[1]) return null;
  if (dentro) return [i, i];
  return [Math.min(i, atual[0]), Math.max(i, atual[1])];
}

function cliqueNaPalavra(i) {
  if (!R.editor.aberto()) {
    R.player.ir(R.dados.palavras[i].s);
    return;
  }
  const intervalo = novoIntervalo(i, intervaloDe(R.editor.rascunho().words));
  R.editor.porPalavras(intervalo ? palavrasDoIntervalo(intervalo[0], intervalo[1]) : null);
}

function indicesDaSelecao() {
  const selecao = globalThis.getSelection ? globalThis.getSelection() : null;
  if (!selecao || selecao.isCollapsed || !selecao.rangeCount) return null;
  const faixa = selecao.getRangeAt(0);
  const achados = spans.filter((span) => span && faixa.intersectsNode(span)).map((span) => Number(span.dataset.i));
  return achados.length > 1 ? [achados[0], achados[achados.length - 1]] : null;
}

function soltarSelecao() {
  const indices = indicesDaSelecao();
  if (!indices) return false;
  globalThis.getSelection().removeAllRanges();
  const palavras = palavrasDoIntervalo(indices[0], indices[1]);
  if (!R.editor.aberto()) R.editor.abrir(null, palavras.start);
  R.editor.porPalavras(palavras);
  return true;
}

function ligarFala() {
  desenharFala();
  const fala = R.el('fala');
  fala.addEventListener('wheel', () => { rolouEm = Date.now(); }, { passive: true });
  fala.addEventListener('touchmove', () => { rolouEm = Date.now(); }, { passive: true });
  fala.addEventListener('mouseup', (evento) => {
    if (soltarSelecao()) return;
    const span = evento.target.closest('.p');
    if (span) cliqueNaPalavra(Number(span.dataset.i));
  });
  R.ouvir('tempo', marcarAgora);
}

R.fala = { ligar: ligarFala, marcarNotas, palavraEm };

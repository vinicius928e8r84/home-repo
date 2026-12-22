var R = globalThis.R || (globalThis.R = {});

var JANELA_S = 3;
var ANTES_S = 1;
var aberta = null;
var trechos = null;

function ouvirSo(video) {
  R.el('cmp-old').muted = video !== R.el('cmp-old');
  R.el('cmp-new').muted = video !== R.el('cmp-new');
}

function repetir() {
  if (!aberta) return;
  [['cmp-old', 0], ['cmp-new', 1]].forEach(([id, i]) => {
    const video = R.el(id);
    if (video.currentTime >= trechos[i][1] || video.currentTime < trechos[i][0] - 0.1) video.currentTime = trechos[i][0];
    if (video.paused) video.play().catch(() => {});
  });
  globalThis.requestAnimationFrame(repetir);
}

function tocarTrechos(nota) {
  const inicio = (t) => Math.max(0, t - ANTES_S);
  trechos = [nota.antes, nota.t].map((t) => [inicio(t), inicio(t) + JANELA_S]);
  [['cmp-old', 0], ['cmp-new', 1]].forEach(([id, i]) => {
    const video = R.el(id);
    video.currentTime = trechos[i][0];
    video.play().catch(() => {});
  });
  globalThis.requestAnimationFrame(repetir);
}

function seguinte(nota) {
  const lista = R.notas.todas().filter((n) => n.de && n.antes != null && !R.notas.fechada(n));
  return lista.slice(lista.findIndex((n) => n.id === nota.id) + 1).find((n) => !n.veredito) || null;
}

function decidir(veredito) {
  const nota = aberta;
  R.notas.decidir(nota.id, veredito);
  const proxima = seguinte(nota);
  if (proxima) {
    R.player.ir(proxima.t);
    comparar(proxima);
  } else {
    fechar();
  }
}

function fechar() {
  aberta = null;
  ['cmp-old', 'cmp-new'].forEach((id) => R.el(id).pause());
  R.el('comparar').hidden = true;
}

function comparar(nota) {
  aberta = R.notas.achar(nota.id) || nota;
  R.player.pausar();
  R.el('comparar').hidden = false;
  R.el('comparar').scrollIntoView({ block: 'nearest' });
  R.el('cmp-old-nome').textContent = 'OLD ' + aberta.de + ' · ' + R.hora(aberta.antes);
  R.el('cmp-new-nome').textContent = 'NEW · ' + R.hora(aberta.t);
  R.el('cmp-texto').textContent = aberta.text;
  ouvirSo(R.el('cmp-new'));
  tocarTrechos(aberta);
}

function desenharSemLugar() {
  const caixa = R.el('sem-lugar');
  caixa.textContent = '';
  const lista = R.dados.sem_lugar || [];
  caixa.hidden = !lista.length;
  if (!lista.length) return;
  caixa.appendChild(R.criar('h2', '', 'Could not place (' + lista.length + ')'));
  caixa.appendChild(R.criar('p', 'apagado', 'These fall in a part the new version cut. They are not counted. Add one at the current time if it still applies.'));
  lista.forEach((nota) => {
    const linha = R.criar('div', 'sem-lugar-nota');
    linha.appendChild(R.criar('span', 'nota-hora', R.horaCurta(nota.t) + ' ' + nota.de));
    linha.appendChild(R.criar('span', 'nota-texto', nota.text));
    const somar = R.criar('button', 'btn btn-xs btn-ghost', 'Add here');
    somar.type = 'button';
    somar.addEventListener('click', () => {
      R.notas.por({ id: '', t: Math.round(R.player.agora() * 1000) / 1000, end: null, kind: nota.kind, text: nota.text, box: null, words: null, video: 'new' });
      somar.disabled = true;
    });
    linha.appendChild(somar);
    caixa.appendChild(linha);
  });
}

function ligarLevadas() {
  desenharSemLugar();
  R.el('cmp-feito').addEventListener('click', () => decidir('feito'));
  R.el('cmp-errado').addEventListener('click', () => decidir('errado'));
  R.el('cmp-fechar').addEventListener('click', fechar);
  ['cmp-old', 'cmp-new'].forEach((id) => {
    R.el(id).src = id === 'cmp-old' && R.dados.antes ? R.dados.antes.src : R.dados.video.src;
    R.el(id).addEventListener('click', () => ouvirSo(R.el(id)));
  });
}

R.levadas = { ligar: ligarLevadas, comparar, aberta: () => aberta };

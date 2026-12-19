var R = globalThis.R || (globalThis.R = {});

function itemDaFalha(falha) {
  const item = R.criar('li', 'conferir-falha');
  item.appendChild(R.criar('b', '', falha.grupo + ' · ' + falha.nome));
  item.appendChild(R.criar('span', '', ': ' + falha.texto));
  if (falha.detalhes.length) {
    const detalhes = R.criar('ul', 'conferir-detalhes');
    falha.detalhes.forEach((d) => detalhes.appendChild(R.criar('li', '', d)));
    item.appendChild(detalhes);
  }
  return item;
}

function desenharConferir() {
  const caixa = R.el('conferir');
  const conferir = R.dados.conferir;
  caixa.hidden = false;
  caixa.textContent = '';
  if (!conferir) {
    caixa.className = 'conferir conferir-sem';
    caixa.appendChild(R.criar('b', '', 'Automatic check (conferir) did not run on this video.'));
    return;
  }
  const falhas = conferir.falhas;
  caixa.className = falhas.length ? 'conferir conferir-falhou' : 'conferir conferir-ok';
  const titulo = falhas.length
    ? 'Automatic check: ' + falhas.length + ' of ' + conferir.medidos + ' checks failed and are still in this version'
    : 'Automatic check: all ' + conferir.medidos + ' checks passed';
  caixa.appendChild(R.criar('b', 'conferir-titulo', titulo));
  if (!falhas.length) return;
  const lista = R.criar('ul', 'conferir-lista');
  falhas.forEach((falha) => lista.appendChild(itemDaFalha(falha)));
  caixa.appendChild(lista);
}

R.conferir = { desenhar: desenharConferir };

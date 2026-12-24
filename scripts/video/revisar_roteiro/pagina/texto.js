var R = globalThis.R || (globalThis.R = {});
var doc = globalThis.document;

var MARCAS = /(`[^`]+`|\*\*[^*]+\*\*|\[[^[\]]+\])/;
var LETRA = /[\p{L}\p{N}'’_-]/u;

function noDaMarca(pedaco) {
  const miolo = pedaco.slice(1, -1);
  if (pedaco.startsWith('**')) return R.criar('b', '', pedaco.slice(2, -2));
  if (pedaco.startsWith('[')) return R.criar('span', 'branco', pedaco);
  return R.criar('code', /^\[[^[\]]+\]$/.test(miolo) ? 'branco' : '', miolo);
}

R.pintar = function pintar(no, texto) {
  texto.split(MARCAS).forEach((pedaco, i) => {
    if (pedaco) no.append(i % 2 ? noDaMarca(pedaco) : doc.createTextNode(pedaco));
  });
  return no;
};

R.unidades = () => [...doc.querySelectorAll('.un')];
R.unidade = (id) => doc.querySelector('.un[data-u="' + id + '"]');
R.cenaDe = (id) => id.slice(0, id.lastIndexOf('/'));

function comprimentoAte(unidade, no, deslocamento) {
  const antes = doc.createRange();
  antes.selectNodeContents(unidade);
  antes.setEnd(no, deslocamento);
  return antes.toString().length;
}

function pontas(faixa, unidade) {
  const texto = unidade.textContent;
  const de = unidade.contains(faixa.startContainer) ? comprimentoAte(unidade, faixa.startContainer, faixa.startOffset) : 0;
  const ate = unidade.contains(faixa.endContainer) ? comprimentoAte(unidade, faixa.endContainer, faixa.endOffset) : texto.length;
  return { de, ate, texto };
}

function aparar({ de, ate, texto }) {
  while (de < ate && /\s/.test(texto[de])) de += 1;
  while (ate > de && /\s/.test(texto[ate - 1])) ate -= 1;
  return { de, ate, texto };
}

function emPalavras(corte) {
  let { de, ate } = aparar(corte);
  const texto = corte.texto;
  if (de >= ate) return null;
  while (de > 0 && LETRA.test(texto[de]) && LETRA.test(texto[de - 1])) de -= 1;
  while (ate < texto.length && LETRA.test(texto[ate - 1]) && LETRA.test(texto[ate])) ate += 1;
  return { de, ate };
}

R.pedaco = function pedaco(unidade, de, ate) {
  const texto = unidade.textContent;
  const fim = ate == null ? texto.length : ate;
  return { u: unidade.dataset.u, de: de || 0, ate: fim, texto: texto.slice(de || 0, fim) };
};

R.pedacosDaFaixa = function pedacosDaFaixa(faixa) {
  const achados = [];
  for (const unidade of R.unidades()) {
    if (!unidade.offsetParent || !faixa.intersectsNode(unidade)) continue;
    const corte = emPalavras(pontas(faixa, unidade));
    if (corte) achados.push({ lingua: unidade.lang, pedaco: R.pedaco(unidade, corte.de, corte.ate) });
  }
  return achados.filter((a) => a.lingua === achados[0].lingua).map((a) => a.pedaco);
};

function pontoEm(unidade, posicao) {
  const nos = doc.createTreeWalker(unidade, globalThis.NodeFilter.SHOW_TEXT);
  let resto = posicao;
  let no = nos.nextNode();
  while (no && resto > no.length) {
    resto -= no.length;
    no = nos.nextNode();
  }
  return no ? [no, resto] : [unidade, 0];
}

R.faixaDe = function faixaDe(pedaco) {
  const unidade = R.unidade(pedaco.u);
  if (!unidade) return null;
  const faixa = doc.createRange();
  faixa.setStart(...pontoEm(unidade, pedaco.de));
  faixa.setEnd(...pontoEm(unidade, pedaco.ate));
  return faixa;
};

R.realcar = function realcar(nome, pedacos) {
  if (!globalThis.CSS || !globalThis.CSS.highlights) return;
  globalThis.CSS.highlights.set(nome, new globalThis.Highlight(...pedacos.map(R.faixaDe).filter(Boolean)));
};

function noMesmoLugar(pedaco) {
  const unidade = R.unidade(pedaco.u);
  return unidade && unidade.textContent.slice(pedaco.de, pedaco.ate) === pedaco.texto ? pedaco : null;
}

function acharEm(unidades, pedaco) {
  const lingua = pedaco.u.slice(-2);
  for (const unidade of unidades) {
    const de = unidade.dataset.u.endsWith(lingua) ? unidade.textContent.indexOf(pedaco.texto) : -1;
    if (de >= 0) return R.pedaco(unidade, de, de + pedaco.texto.length);
  }
  return null;
}

function acharPedaco(pedaco) {
  const mesmo = noMesmoLugar(pedaco);
  if (mesmo) return mesmo;
  const todas = R.unidades();
  const daCena = todas.filter((u) => R.cenaDe(u.dataset.u) === R.cenaDe(pedaco.u));
  return acharEm(daCena, pedaco) || (pedaco.texto.includes(' ') ? acharEm(todas, pedaco) : null);
}

R.ancorar = function ancorar(nota) {
  if (!nota.pedacos.length) return R.cena(nota.cena) ? [] : null;
  const achados = nota.pedacos.map(acharPedaco);
  return achados.every(Boolean) ? achados : null;
};

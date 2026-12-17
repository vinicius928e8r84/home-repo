const { document } = globalThis;

export function el(tag, props = {}, filhos = []) {
  const no = document.createElement(tag);
  Object.assign(no, props);
  no.append(...filhos);
  return no;
}

export function botao(texto, aoClicar, classe = '') {
  return el('button', { type: 'button', className: classe, textContent: texto, onclick: aoClicar });
}

function limpa(texto) {
  return texto.toLowerCase().replace(/[^\w']/g, '');
}

function linha(rotulo, itens) {
  return el('div', { className: 'linha' }, [el('span', { textContent: rotulo }), ...itens]);
}

function botaoDeFatia(fatia, ativa, aoClicar, extra = '') {
  const classe = [extra, fatia.ligada ? 'ligada' : '', ativa ? 'ativa' : ''].join(' ').trim();
  return botao(fatia.t, aoClicar, classe);
}

function descricaoDoMapa(mapa) {
  const blocos = (mapa.blocos || []).join(' | ');
  return `forte: ${(mapa.forte || []).join(', ')} · blocos: ${blocos} · entonação: ${mapa.entonacao || '?'}`;
}

export function cartaoDaFrase(frase, numero, contexto) {
  const { sel, escolher } = contexto;
  const forte = new Set((frase.mapa.forte || []).flatMap(t => t.split(/\s+/).map(limpa)));
  const ativo = (unidade, indice) => sel.frase === numero && sel.unidade === unidade && sel.indice === indice;
  const lista = (unidade, chave, extra) => frase[chave].map((f, i) => botaoDeFatia(f, ativo(unidade, i), () => escolher(unidade, i, numero), extra(f)));
  const palavras = lista('palavra', 'palavras', f => (forte.has(limpa(f.t)) ? 'palavra forte' : 'palavra'));
  const acoes = ['frase', 'palavras fortes', 'tres jeitos'].map(u => botao(u === 'tres jeitos' ? 'três jeitos' : u, () => escolher(u, 0, numero), ativo(u, 0) ? 'ativa' : ''));
  return el('div', { className: 'frase' }, [
    el('div', { className: 'mapa', textContent: descricaoDoMapa(frase.mapa) }),
    linha('palavras', palavras), linha('três palavras', lista('tres palavras', 'tres', () => '')),
    linha('blocos', lista('bloco', 'blocos', () => '')), linha('frase', acoes),
  ]);
}

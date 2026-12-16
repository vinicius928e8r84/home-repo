export const LISTAS = { palavra: 'palavras', 'tres palavras': 'tres', bloco: 'blocos' };
export const UNIDADE_NO_REGISTRO = { 'tres jeitos': 'frase', cena: 'paragrafo' };

export function trechoDe(dados, id) {
  return dados.trechos.find(t => t.id === id);
}

function segmento(trecho, jeito, fatia, rotulo) {
  return { url: `audio/${trecho.jeitos[jeito].audio}`, a: fatia.a, b: fatia.b, rotulo: rotulo || fatia.t };
}

function doParagrafo(trecho, jeito) {
  const frases = trecho.jeitos[jeito].frases;
  const inteiro = { a: frases[0].frase.a, b: frases[frases.length - 1].frase.b, t: `${trecho.id} inteiro` };
  return segmento(trecho, jeito, inteiro);
}

function dosTresJeitos(dados, sel) {
  const trecho = trechoDe(dados, sel.trecho);
  return dados.jeitos.map(j => segmento(trecho, j, trecho.jeitos[j].frases[sel.frase].frase, `${j}: ${trecho.jeitos[j].frases[sel.frase].texto}`));
}

function daCena(dados, sel) {
  const atual = trechoDe(dados, sel.trecho);
  return dados.trechos.filter(t => t.cena === atual.cena).map(t => doParagrafo(t, sel.jeito));
}

export function segmentos(dados, sel) {
  const trecho = trechoDe(dados, sel.trecho);
  if (sel.unidade === 'cena') return daCena(dados, sel);
  if (sel.unidade === 'paragrafo') return [doParagrafo(trecho, sel.jeito)];
  if (sel.unidade === 'tres jeitos') return dosTresJeitos(dados, sel);
  const frase = trecho.jeitos[sel.jeito].frases[sel.frase];
  if (sel.unidade === 'frase') return [segmento(trecho, sel.jeito, frase.frase)];
  if (sel.unidade === 'palavras fortes') return frase.fortes.map(f => segmento(trecho, sel.jeito, f));
  return [segmento(trecho, sel.jeito, frase[LISTAS[sel.unidade]][sel.indice])];
}

export function contextoDoRegistro(sel, extras) {
  const unidade = UNIDADE_NO_REGISTRO[sel.unidade] || sel.unidade;
  const base = { exercicio: sel.exercicio, unidade, jeito: sel.jeito, padrao: sel.padrao, trecho: sel.trecho, variante: sel.variante || '' };
  return { ...base, frase: sel.frase + 1, indice: sel.indice, ...extras };
}

export function termosDoDia(dados) {
  const dosErros = dados.ordem.palavras.map(p => p.palavra);
  const fortes = dados.trechos.flatMap(t => t.jeitos.neutra.frases.flatMap(f => (f.mapa.forte || []).map(x => x.toLowerCase())));
  return [...new Set([...dosErros, ...fortes])].slice(0, 8);
}

export function acharTermo(dados, termo) {
  for (const trecho of dados.trechos) {
    const frases = trecho.jeitos.neutra.frases;
    for (let f = 0; f < frases.length; f += 1) {
      const indice = frases[f].palavras.findIndex(p => p.t.toLowerCase().replace(/[^\w']/g, '') === termo);
      if (indice >= 0) return { trecho: trecho.id, frase: f, indice, unidade: 'palavra' };
    }
  }
  return null;
}

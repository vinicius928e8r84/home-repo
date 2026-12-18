import { sinal, virgula } from './partes.mjs';

export const GRAU = ['', 'perto', 'longe'];
const TIPOS = ['tom', 'forca', 'duracao'];
const FORCA = {
  faltou: { sinal: '○', nome: 'faltou força', frase: 'O modelo dá força nesta palavra e você não deu.' },
  a_mais: { sinal: '●', nome: 'força a mais', frase: 'Você deu força nesta palavra e o modelo não dá.' },
};
const LONGE = 2;

function doTom(m) {
  const lado = m.d > 0 ? 'acima' : 'abaixo';
  return {
    curto: sinal(m.d), chip: `tom ${sinal(m.d)} st`,
    longo: `Tom ${virgula(Math.abs(m.d))} semitons ${lado} do modelo: você ${sinal(m.voce)}, modelo ${sinal(m.modelo)}, cada voz contra a própria média.`,
  };
}

function daForca(m) {
  const tipo = FORCA[m.tipo];
  if (m.d == null) return { curto: tipo.sinal, chip: tipo.nome, longo: tipo.frase };
  return {
    curto: `${tipo.sinal}${sinal(m.d)}`, chip: `${tipo.nome} (${sinal(m.d)} st)`,
    longo: `${tipo.frase} Altura sobre as vizinhas, você menos modelo: ${sinal(m.d)} semitons.`,
  };
}

function daDuracao(m) {
  return {
    curto: `${virgula(m.vezes)}×`, chip: `duração ${virgula(m.vezes)}×`,
    longo: `Durou ${virgula(m.voce, 2)} s; a do modelo, no seu ritmo, daria ${virgula(m.modelo, 2)} s (${sinal(m.d, 2)} s).`,
  };
}

const TEXTOS = { tom: doTom, forca: daForca, duracao: daDuracao };

export function marcasDe(palavra) {
  const diverge = (palavra.dentro && palavra.voce?.diverge) || {};
  return TIPOS.filter(tipo => diverge[tipo]).map(tipo => ({ tipo, grau: diverge[tipo].grau, ...TEXTOS[tipo](diverge[tipo]) }));
}

function contagem(marcas) {
  const [longe, perto] = [marcas.filter(m => m.grau === LONGE).length, marcas.filter(m => m.grau === 1).length];
  const partes = [longe ? `${longe} longe` : '', perto ? `${perto} perto` : ''].filter(Boolean);
  return { texto: partes.join(' · ') || 'nenhuma', nota: longe ? 2 : perto ? 1 : 0 };
}

function contagemDaForca(marcas, palavras) {
  const tipos = palavras.map(p => p.voce?.diverge?.forca?.tipo).filter(Boolean);
  const [faltou, aMais] = [tipos.filter(t => t === 'faltou').length, tipos.filter(t => t === 'a_mais').length];
  const partes = [faltou ? `${faltou} faltou` : '', aMais ? `${aMais} a mais` : ''].filter(Boolean);
  return { texto: partes.join(' · ') || 'nenhuma', nota: marcas.length ? 2 : 0 };
}

function comoFoi({ tom_st: tom, duracao_s: duracao, forca }) {
  return {
    tom: `Tom médio de cada palavra, cada voz contra a própria média no trecho; a marca é você menos o modelo. Perto a partir de ${virgula(tom[0])} semitons, longe a partir de ${virgula(tom[1])}.`,
    forca: `O mesmo critério de palavra forte (${virgula(forca.altura_acima_da_linha_st)} semitom acima das vizinhas, com energia ou duração junto), aplicado às duas vozes. Marca onde só uma delas deu força; o número é a diferença de altura sobre as vizinhas.`,
    duracao: `Duração de cada palavra contra a do modelo levada para o seu ritmo (soma das suas palavras dividida pela soma das dele). Perto a partir de ${virgula(duracao[0], 2)} s de diferença, longe a partir de ${virgula(duracao[1], 2)} s.`,
  };
}

const NOMES = { tom: 'Tom, por palavra', forca: 'Força, por palavra', duracao: 'Duração, por palavra' };

export function linhasDeDivergencia(palavras, tentativa, dados) {
  if (!tentativa) return [];
  const textos = comoFoi(dados.divergencia);
  const marcas = palavras.flatMap(marcasDe);
  return TIPOS.map(tipo => {
    const doTipo = marcas.filter(m => m.tipo === tipo);
    const { texto, nota } = tipo === 'forca' ? contagemDaForca(doTipo, palavras.filter(p => p.dentro)) : contagem(doTipo);
    return { chave: `onde-${tipo}`, nome: NOMES[tipo], unidade: 'palavras fora', voce: texto, modelo: null, nota, como: textos[tipo] };
  });
}

export function maiores(linhas) {
  const chips = [];
  let menores = 0;
  linhas.forEach((linha, n) => {
    for (const palavra of linha.palavras) {
      const marcas = marcasDe(palavra);
      const fortes = marcas.filter(m => m.grau === LONGE);
      menores += marcas.length - fortes.length;
      if (fortes.length) chips.push({ frase: linha.frase.id, n: n + 1, i: palavra.i, t: palavra.t, texto: fortes.map(m => m.chip).join(' · ') });
    }
  });
  return { chips, menores };
}

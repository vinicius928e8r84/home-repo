import * as nucleo from './nucleo.mjs';
import * as som from './som.mjs';

const TOLERANCIA_S = 0.03;
const { estado } = nucleo;
let vez = 0;

function faixaDoModelo(alvo) {
  const { de, ate } = nucleo.faixaDe(alvo);
  const palavras = alvo.palavras.slice(de, ate).map((p, k) => ({
    frase: alvo.id, i: de + k, inicio: alvo.cortes[de + k], fim: alvo.cortes[de + k + 1], ancora: p.inicio,
  }));
  return { canal: 'modelo', url: `/${alvo.audio}`, de: alvo.cortes[de], ate: alvo.cortes[ate], palavras };
}

function faixaDaVoz(leitura) {
  if (!leitura?.toca) return null;
  const palavras = leitura.palavras.map((p, k) => ({
    frase: leitura.frase, i: leitura.de + k, inicio: p.inicio ?? null, fim: p.fim ?? null, ancora: p.inicio ?? null,
  }));
  return { canal: 'voce', url: `/gravacoes/${leitura.arquivo}`, ...leitura.toca, palavras };
}

export function alinhadas(modelo, voz) {
  const k = voz.palavras.findIndex((p, j) => p.ancora != null && modelo.palavras[j]);
  if (k < 0) return [{ ...modelo, atraso: 0 }, { ...voz, atraso: 0 }];
  const antes = [modelo, voz].map(faixa => faixa.palavras[k].ancora - faixa.de);
  const maior = Math.max(...antes);
  return [modelo, voz].map((faixa, n) => ({ ...faixa, ancora: faixa.palavras[k].ancora, atraso: maior - antes[n] }));
}

const vozDe = alvo => faixaDaVoz(nucleo.leituraDe(alvo));
const passoDe = faixa => ({ faixas: [{ ...faixa, atraso: 0 }], juntos: false });

function seguida(leituras) {
  const faixas = leituras.map(faixaDaVoz);
  return { ...faixas[0], ate: faixas.at(-1).ate, palavras: faixas.flatMap(faixa => faixa.palavras) };
}

function daVoz() {
  const leituras = nucleo.alvos().map(nucleo.leituraDe).filter(leitura => leitura?.toca);
  const mesma = leituras.length > 1 && leituras.every(leitura => leitura.doPonto && leitura.doPonto === leituras[0].doPonto);
  return mesma ? [passoDe(seguida(leituras))] : leituras.map(leitura => passoDe(faixaDaVoz(leitura)));
}

function emSeguida() {
  return nucleo.alvos().flatMap(alvo => {
    const voz = vozDe(alvo);
    return voz ? [passoDe(faixaDoModelo(alvo)), passoDe(voz)] : [passoDe(faixaDoModelo(alvo))];
  });
}

function juntos() {
  return nucleo.alvos().flatMap(alvo => {
    const voz = vozDe(alvo);
    return voz ? [{ faixas: alinhadas(faixaDoModelo(alvo), voz), juntos: true }] : [];
  });
}

const MODOS = { modelo: () => nucleo.alvos().map(alvo => passoDe(faixaDoModelo(alvo))), voce: daVoz, dois: emSeguida, juntos };

export const temVoz = () => nucleo.alvos().some(alvo => nucleo.leituraDe(alvo)?.toca);

function aquecer(passos) {
  for (const passo of passos) {
    for (const faixa of passo.faixas) som.carregar(faixa.url).catch(() => null);
  }
}

async function percorrer(passos, minha) {
  for (const passo of passos) {
    estado.tocando.passo = passo;
    const inteiro = await som.tocar(passo.faixas, passo.juntos);
    if (minha !== vez || !inteiro) return false;
  }
  return true;
}

export async function ouvir(modo) {
  const passos = estado.gravando ? [] : MODOS[modo]();
  if (!passos.length) return false;
  vez += 1;
  const minha = vez;
  estado.tocando = { modo, passo: passos[0] };
  nucleo.avisar();
  aquecer(passos);
  try {
    const inteiro = await percorrer(passos, minha);
    if (minha !== vez) return false;
    if (estado.tocando) {
      estado.tocando = null;
      nucleo.avisar();
    }
    return inteiro;
  } catch (erro) {
    return minha === vez ? nucleo.falhar(erro) : false;
  }
}

function noTempo(faixa, t) {
  let ultima = null;
  for (const palavra of faixa.palavras) {
    if (palavra.inicio == null) continue;
    if (ultima && t < palavra.inicio - TOLERANCIA_S) break;
    ultima = palavra;
  }
  if (!ultima) return { frase: null, i: null };
  const soando = t >= ultima.inicio - TOLERANCIA_S && t < ultima.fim + TOLERANCIA_S;
  return { frase: ultima.frase, i: soando ? ultima.i : null };
}

export function cursores() {
  const passo = estado.tocando?.passo;
  if (!passo) return [];
  const tempos = som.posicoes();
  return passo.faixas.filter(faixa => tempos[faixa.canal] != null)
    .map(faixa => ({ quem: faixa.canal, t: tempos[faixa.canal], ...noTempo(faixa, tempos[faixa.canal]) }));
}

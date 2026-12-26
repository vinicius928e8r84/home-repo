import { S, lembrado, lembrar } from './nucleo.mjs';

const { localStorage } = globalThis;
const COPIA = 'yt-copia';
const ESPERA = 20e3;
export const V = { foco: null, ver: {}, aba: 'falas', adiados: [] };

export const itens = () => S.dados?.itens ?? [];
export const item = id => itens().find(p => p.id === id);
const PARA_DECIDIR = ['falhou', 'decidir'];
const lugar = p => (V.adiados.includes(p.id) ? 2 : PARA_DECIDIR.indexOf(p.estado));
export const pendentes = () => itens().filter(p => PARA_DECIDIR.includes(p.estado)).sort((a, b) => lugar(a) - lugar(b) || V.adiados.indexOf(a.id) - V.adiados.indexOf(b.id));
export const atual = () => item(V.foco) ?? pendentes()[0];

const guardado = p => lembrado(`yt:${p.id}`) ?? {};
const trocar = (p, novo) => lembrar(`yt:${p.id}`, { ...guardado(p), ...novo });
export function escolha(p) {
  const aqui = guardado(p);
  return aqui.visto === p.visto && aqui.escolha ? aqui.escolha : p.escolha;
}
export const escolher = (p, nova) => trocar(p, { visto: p.visto, escolha: { ...escolha(p), ...nova } });
export const notas = p => (p.estado === 'mudando' ? p.notas : guardado(p).notas ?? []);
export const notaDe = (p, alvo) => notas(p).find(n => n.alvo === alvo);
export const trocarNotas = (p, novas) => trocar(p, { notas: novas });
export const porNota = (p, nota) => trocarNotas(p, [...notas(p).filter(n => n.alvo !== nota.alvo), nota]);
export const verPar = p => V.ver[p.id] ?? escolha(p).par;

export const quando = p => `${p.dia}, ${p.hora}`;
export const relogio = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
export const quais = lista => lista.map(n => n + 1).join(', ').replace(/, (\d+)$/, ' e $1');
export const midia = (p, nome) => `midia/${encodeURIComponent(p.id)}/${nome}?v=${p.visto.slice(0, 12)}`;
export const titulo = p => (p.curto ? p.titulo : p.pares[escolha(p).par] ?? p.titulo);
export function tempo(lista) {
  const segundos = lista.reduce((soma, p) => soma + (p.duracao || 40), 0);
  return segundos < 60 ? `${Math.round(segundos)} s` : `${Math.round(segundos / 60)} min`;
}

export async function ler() {
  try {
    const r = await fetch('dados.json', { cache: 'no-store', signal: AbortSignal.timeout(ESPERA) });
    if (!r.ok) throw new Error(r.status);
    const dados = await r.json();
    lembrar(COPIA, dados);
    S.semRede = false;
    return dados;
  } catch {
    S.semRede = true;
    return lembrado(COPIA);
  }
}

export async function mandar(acao, corpo) {
  try {
    const r = await fetch(acao, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Na-Mao': '1' },
      body: JSON.stringify({ itens: [corpo] }), signal: AbortSignal.timeout(ESPERA),
    });
    const resposta = await r.json();
    return r.ok ? resposta : { erro: resposta.erro ?? 'o servidor recusou' };
  } catch {
    return { erro: 'Sem resposta do servidor. Não sei se valeu: veja o estado antes de tocar de novo' };
  }
}
export const esquecer = p => localStorage.removeItem(`um-por-vez:yt:${p.id}`);

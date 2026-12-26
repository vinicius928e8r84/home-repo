import { S, lembrado, lembrar } from './nucleo.mjs';

const todas = () => S.notas ?? lembrado('notas') ?? {};
export const notasDe = p => todas()[p.id] ?? [];
export const notaEm = (p, chave, trecho) => notasDe(p).find(n => n.chave === chave && n.trecho === trecho);
export function trocarNotas(id, lista) {
  const { [id]: _, ...outros } = todas();
  const novas = lista.length ? { ...outros, [id]: lista } : outros;
  S.notas = lembrar('notas', novas) ? null : novas;
}
export function tirarNotas(p, notas) {
  const fora = notas.map(n => n.uid);
  trocarNotas(p.id, notasDe(p).filter(n => !fora.includes(n.uid)));
}
export function devolverNotas(p, notas) {
  tirarNotas(p, notas);
  trocarNotas(p.id, [...notas, ...notasDe(p)]);
}
export function porNota(p, nota) {
  const outras = notasDe(p).filter(n => nota.alvo === 'geral' || n.chave !== nota.chave || n.trecho !== nota.trecho);
  trocarNotas(p.id, [...outras, { ...nota, versao: p.versao, uid: crypto.randomUUID() }]);
}

export const rascunho = chave => lembrado('rascunhos')?.[chave] ?? '';
export function guardarRascunho(chave, texto) {
  const { [chave]: _, ...outros } = lembrado('rascunhos') ?? {};
  lembrar('rascunhos', texto ? { ...outros, [chave]: texto } : outros);
}

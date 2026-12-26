import { S, lembrado, lembrar } from './nucleo.mjs';

function todas() {
  S.notas ??= lembrado('notas') ?? {};
  return S.notas;
}
export const notasDe = p => todas()[p.id] ?? [];
export const notaEm = (p, chave, trecho) => notasDe(p).find(n => n.chave === chave && n.trecho === trecho);
export function trocarNotas(id, lista) {
  todas()[id] = lista;
  if (!lista.length) delete S.notas[id];
  lembrar('notas', S.notas);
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

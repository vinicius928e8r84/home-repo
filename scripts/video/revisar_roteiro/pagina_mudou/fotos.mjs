const unir = (a, b) => [...new Set([...a, ...b])];

export const faltaEm = (nota, aqui) => nota.faltaEm || (nota.faltaImagem ? [aqui] : []);
export const faltaAqui = (nota, aqui) => faltaEm(nota, aqui).includes(aqui);

function comFalta(nota, aqui, sim) {
  const outros = faltaEm(nota, aqui).filter((a) => a !== aqui);
  const donos = sim ? [...outros, aqui] : outros;
  return { ...nota, faltaEm: donos, faltaImagem: donos.length > 0 };
}

export function olhar(esta) {
  const ids = esta.fotos.ids();
  ids.forEach((i) => esta.vistas.add(i));
  esta.viu ||= ids.length + esta.fotos.pendentes() > 0;
}

export function comFotos({ nota, fotos, pronta, vistas, viu }, aqui) {
  if (!fotos || !pronta || !viu) return nota;
  const deFora = (nota.imagens || []).filter((i) => !vistas.has(i));
  return comFalta({ ...nota, imagens: unir(deFora, fotos.ids()) }, aqui, fotos.pendentes() > 0);
}

export const vazia = (nota) => !nota.texto?.trim() && !nota.imagens?.length && !nota.faltaImagem;

export function mudouNota(a, b) {
  return ["texto", "faltaImagem", "apagada", "imagens", "faltaEm"].some((c) => String(a[c] || "") !== String(b[c] || ""));
}

export function motivo(nota, aqui, { recusa, temAlgo }) {
  if (!faltaAqui(nota, aqui)) return "está em outro aparelho e ainda não subiu. Abra esta página nele";
  if (recusa) return "foi recusada: " + recusa.replace(/\.$/, "") + ". Abra a nota e tire a imagem";
  return temAlgo ? "ainda está subindo" : "não está mais neste aparelho. Abra a nota e anexe de novo";
}

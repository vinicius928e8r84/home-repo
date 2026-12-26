import { S, limpo, nomeDaImagem } from './nucleo.mjs';
import { notaEm, notasDe } from './notas.mjs';
import { tocador } from './video.mjs';

const MEIO = 50;
const recadoMeu = nota => (nota ? `<span class="minha">${limpo(nota.texto)}</span>` : '');
const novidade = (p, linha) => S.trocou?.id === p.id && !S.trocou.antes.includes(linha);

const linhasDe = (parte, i) => parte.texto.split('\n').map((texto, k) => ({ chave: `t${i}-${k}`, texto }));
const naTela = p => p.partes.flatMap((parte, i) => [
  ...linhasDe(parte, i).map(l => `${l.chave}:${l.texto}`),
  `i${i}:${nomeDaImagem(parte.imagem)}`,
]);
export function notasSoltas(p) {
  const pontos = naTela(p);
  return notasDe(p).filter(n => !pontos.includes(`${n.chave}:${n.trecho}`));
}

function linha(p, { chave, texto }, toca) {
  if (!texto.trim()) return '<i class="vao"></i>';
  const dentro = novidade(p, texto) ? `<mark>${limpo(texto)}</mark>` : limpo(texto);
  if (!toca) return `<span class="linha">${dentro}</span>`;
  const nota = notaEm(p, chave, texto);
  return `<button class="linha" data-a="anotar" data-id="${limpo(p.id)}" data-chave="${chave}" ${nota ? 'data-tem' : ''}>${dentro}</button>${recadoMeu(nota)}`;
}
function video(p, parte, i, toca) {
  const filme = tocador(parte, `Vídeo da parte ${i + 1}`);
  if (!toca) return filme;
  const nota = notaEm(p, `i${i}`, nomeDaImagem(parte.imagem));
  return `${filme}<button class="no-video" data-a="anotar" data-id="${limpo(p.id)}" data-chave="i${i}">Anotar no vídeo</button>${recadoMeu(nota)}`;
}
function imagem(p, parte, i, toca) {
  const url = parte.imagem;
  if (!url) return '';
  if (parte.capa) return video(p, parte, i, toca);
  const img = `<img src="${limpo(url)}" alt="Imagem da parte ${i + 1}">`;
  if (!toca) return `<span class="foto">${img}</span>`;
  const nota = notaEm(p, `i${i}`, nomeDaImagem(url));
  const ponto = nota ? `<i style="left:${Number(nota.x)}%;top:${Number(nota.y)}%"></i>` : '';
  return `<button class="foto" data-a="anotar" data-id="${limpo(p.id)}" data-chave="i${i}" aria-label="Anotar na imagem da parte ${i + 1}">${img}${ponto}</button>${recadoMeu(nota)}`;
}
export function xPost(p, toca = false) {
  const total = p.partes.length;
  const parte = (t, i) => `<article class="${i < total - 1 ? 'segue' : ''}"><span class="rosto" aria-hidden="true">V</span><div>
    <p class="quem"><b>Vinicius</b> @fromvinicius${total > 1 ? `<em>${i + 1} de ${total}</em>` : ''}</p>
    <div class="texto">${linhasDe(t, i).map(l => linha(p, l, toca)).join('\n')}</div>${imagem(p, t, i, toca)}</div></article>`;
  return `<div class="x">${p.partes.map(parte).join('')}</div>`;
}

export function pontoDe(p, chave, toque) {
  if (!chave) return { chave: 'geral', alvo: 'geral', trecho: '' };
  const [i, k] = chave.slice(1).split('-').map(Number);
  if (chave[0] === 't') return { chave, alvo: 'texto', trecho: p.partes[i].texto.split('\n')[k] };
  if (p.partes[i].capa) return { chave, alvo: 'video', trecho: nomeDaImagem(p.partes[i].imagem) };
  return { chave, alvo: 'imagem', trecho: nomeDaImagem(p.partes[i].imagem), x: toque.x ?? MEIO, y: toque.y ?? MEIO };
}

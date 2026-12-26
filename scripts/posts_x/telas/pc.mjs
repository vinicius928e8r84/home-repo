import { $ } from './nucleo.mjs';

const { document } = globalThis;
const largo = globalThis.matchMedia('(min-width: 900px)');
const MENOR_IMAGEM = 200;
const FOLGA = 24;

export function ajustarImagens() {
  const papel = $('.papel');
  const imagens = [...document.querySelectorAll('.papel .x img, .papel .x video')];
  if (!papel || !imagens.length) return;
  for (const img of imagens) img.style.maxHeight = largo.matches ? '0px' : '';
  if (!largo.matches) return;
  const sobra = papel.clientHeight - papel.firstElementChild.offsetHeight - FOLGA;
  const altura = Math.max(MENOR_IMAGEM, Math.floor(sobra / imagens.length) - 2);
  for (const img of imagens) img.style.maxHeight = `${altura}px`;
}

globalThis.addEventListener('resize', ajustarImagens);
document.fonts?.ready.then(ajustarImagens);

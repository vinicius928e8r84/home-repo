import { $, decidir, limpo, mini, titulo } from './nucleo.mjs';

const { document } = globalThis;
const largo = globalThis.matchMedia('(min-width: 900px)');
const MENOR_IMAGEM = 200;

export function proximos(p) {
  const linha = o => `<li><button data-a="focar" data-id="${limpo(o.id)}" aria-current="${o === p}">${mini(o)}<span>${limpo(titulo(o))}</span></button></li>`;
  return `<nav class="proximos" aria-label="Fila"><h2>Fila para decidir</h2><ul>${decidir().map(linha).join('')}</ul></nav>`;
}

export function ajustarImagens() {
  const papel = $('.papel');
  const imagens = [...document.querySelectorAll('.papel .x img')];
  if (!papel || !imagens.length) return;
  if (!largo.matches) {
    for (const img of imagens) img.style.maxHeight = '';
    return;
  }
  for (const img of imagens) img.style.maxHeight = '0px';
  const sobra = papel.clientHeight - papel.firstElementChild.offsetHeight - 24;
  const altura = Math.max(MENOR_IMAGEM, Math.floor(sobra / imagens.length) - 2);
  for (const img of imagens) img.style.maxHeight = `${altura}px`;
}

export function rolarFila() {
  const lista = $('.proximos ul');
  const aberto = $('.proximos [aria-current=true]');
  if (!lista || !aberto) return;
  lista.scrollTop = aberto.offsetTop - lista.offsetTop - lista.clientHeight / 2 + aberto.offsetHeight / 2;
}

globalThis.addEventListener('resize', ajustarImagens);
document.fonts?.ready.then(ajustarImagens);

import { limpo } from './nucleo.mjs';

const { document } = globalThis;

export const tocador = (parte, nome) => `<video class="filme" controls playsinline preload="metadata" poster="${limpo(parte.capa)}" src="${limpo(parte.imagem)}" aria-label="${limpo(nome)}"></video>`;

const naMesa = () => [...document.querySelectorAll('.papel video')];
export function guardarVideos() {
  const antes = naMesa().map(video => ({ video, tocando: !video.paused && !video.ended }));
  return () => {
    for (const novo of naMesa()) {
      const velho = antes.find(a => a.video.src === novo.src);
      if (!velho) continue;
      novo.replaceWith(velho.video);
      if (velho.tocando) velho.video.play().catch(() => {});
    }
  };
}

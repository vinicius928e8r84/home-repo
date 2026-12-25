"use strict";

(() => {
  const PERTO_MAX = 6;

  function criarVista(atual, pintar) {
    const vista = { escala: 1, x: 0, y: 0, atual };

    function prender() {
      const folga = (vista.escala - 1) / 2;
      vista.x = Math.min(folga, Math.max(-folga, vista.x));
      vista.y = Math.min(folga, Math.max(-folga, vista.y));
      pintar();
    }

    function ampliar(vezes, ponto) {
      const antes = vista.escala;
      vista.escala = Math.min(PERTO_MAX, Math.max(1, antes * vezes));
      const razao = vista.escala / antes;
      const { x, y } = ponto || { x: 0, y: 0 };
      vista.x = x + (vista.x - x) * razao;
      vista.y = y + (vista.y - y) * razao;
      prender();
    }

    function andar(x, y) {
      vista.x += x;
      vista.y += y;
      prender();
    }

    return Object.assign(vista, { ampliar, andar });
  }

  function ligarDedos(palco, vista, atual) {
    const dedos = new Map();
    let pinca = null;

    function relativo(x, y) {
      const onde = atual().getBoundingClientRect();
      return { x: (x - onde.left) / onde.width - 0.5, y: (y - onde.top) / onde.height - 0.5 };
    }

    function medirPinca() {
      const [a, b] = [...dedos.values()];
      return { longe: Math.hypot(a.x - b.x, a.y - b.y), meio: relativo((a.x + b.x) / 2, (a.y + b.y) / 2) };
    }

    function arrastar(antes, evento) {
      const onde = atual().getBoundingClientRect();
      vista.andar((evento.clientX - antes.x) / onde.width, (evento.clientY - antes.y) / onde.height);
    }

    function mover(evento) {
      const antes = dedos.get(evento.pointerId);
      if (!antes) return;
      dedos.set(evento.pointerId, { x: evento.clientX, y: evento.clientY });
      if (dedos.size === 1 && vista.escala > 1) arrastar(antes, evento);
      if (dedos.size !== 2) return;
      const nova = medirPinca();
      if (pinca) vista.ampliar(nova.longe / pinca.longe, nova.meio);
      pinca = nova;
    }

    function largar(evento) {
      dedos.delete(evento.pointerId);
      pinca = null;
    }

    palco.addEventListener("pointerdown", (e) => { if (dedos.size < 2) dedos.set(e.pointerId, { x: e.clientX, y: e.clientY }); });
    palco.addEventListener("pointermove", mover);
    for (const fim of ["pointerup", "pointercancel", "pointerleave"]) palco.addEventListener(fim, largar);
    return relativo;
  }

  globalThis.lente = { criarVista, ligarDedos };
})();

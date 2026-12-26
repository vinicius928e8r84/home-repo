"use strict";

(() => {
  const doc = globalThis.document;
  const { criar } = globalThis.visual;
  const { envio, recibo } = globalThis;
  const alvo = (id) => doc.getElementById(id);
  const TRECHO = 80;

  function areaDa(caixa) {
    const peca = caixa.querySelector("img.peca, video.peca");
    const r = (peca || caixa).getBoundingClientRect();
    const [largo, alto] = peca ? [peca.naturalWidth || peca.videoWidth, peca.naturalHeight || peca.videoHeight] : [];
    if (!largo || !alto) return r;
    const escala = Math.min(r.width / largo, r.height / alto);
    const [width, height] = [largo * escala, alto * escala];
    return { left: r.left + (r.width - width) / 2, top: r.top + (r.height - height) / 2, width, height };
  }

  function ondeTocou(evento) {
    const caixa = evento.target.closest("[data-anota]") || alvo("slide");
    const r = areaDa(caixa);
    const trecho = [...(evento.target.textContent || evento.target.alt || "").trim()].slice(0, TRECHO).join("");
    const [x, y] = evento.detail ? [(evento.clientX - r.left) / r.width, (evento.clientY - r.top) / r.height] : [0.5, 0.5];
    return { elemento: caixa.dataset.anota || "tela", opcao: caixa.dataset.opcao || "", trecho, x, y };
  }

  function presas() {
    return envio.fila().filter((i) => i.tipo === "nota" || i.tipo === "apagar");
  }

  function todas(d) {
    const dela = presas().filter((i) => i.corpo.id === d.id);
    const naFila = new Map(dela.map((i) => [i.corpo.evento, i]));
    const salvas = d.notas || [];
    const jaSalvas = new Set(salvas.map((n) => n.evento));
    const novas = dela.filter((i) => !jaSalvas.has(i.corpo.evento));
    const juntas = [...salvas, ...novas.map((i) => i.corpo)].map((n) => {
      const item = naFila.get(n.evento);
      return item ? { ...n, ...item.corpo, quantas: item.quantas || 0, pendente: item } : { ...n, quantas: n.imagens?.length || 0, id: d.id };
    });
    return juntas.filter((n) => n.pendente?.tipo !== "apagar");
  }

  function caixaDa(nota) {
    return [...doc.querySelectorAll("[data-anota]")].find((c) => c.dataset.anota === nota.elemento && (c.dataset.opcao || "") === (nota.opcao || "")) || alvo("slide");
  }

  function cortado({ x, y }, janela) {
    const r = janela?.getBoundingClientRect();
    return Boolean(r) && (x < r.left || x > r.right || y < r.top || y > r.bottom);
  }

  function lugarDa(nota) {
    const achada = caixaDa(nota);
    const sumida = !achada.offsetWidth && !achada.closest(".janela");
    const caixa = sumida ? alvo("slide") : achada;
    const cheia = doc.querySelector(".ampliada");
    const r = areaDa(caixa);
    if (!r.width || (cheia && !cheia.contains(caixa))) return null;
    const lugar = { x: r.left + r.width * nota.x, y: r.top + r.height * nota.y };
    return cortado(lugar, caixa.closest(".janela")) ? null : lugar;
  }

  function pino(nota, i, abrir) {
    const lugar = lugarDa(nota);
    if (!lugar) return null;
    const feito = criar("button", String(i + 1), "pino" + (nota.pendente ? " nao" : ""));
    feito.type = "button";
    feito.dataset.livre = "";
    feito.setAttribute("aria-label", "Nota " + (i + 1) + ": " + recibo.comImagens(nota.texto, nota.quantas));
    feito.style.left = lugar.x + "px";
    feito.style.top = lugar.y + "px";
    feito.addEventListener("click", () => abrir(nota, i + 1, lugar));
    return feito;
  }

  function pinos(d, abrir) {
    alvo("pinos").replaceChildren(...(d ? todas(d).map((n, i) => pino(n, i, abrir)).filter(Boolean) : []));
  }

  function linha(nota, i, abrir) {
    const feita = criar("li");
    const botao = criar("button", "Mudar");
    botao.type = "button";
    botao.dataset.livre = "";
    botao.setAttribute("aria-label", "Mudar a nota " + (i + 1));
    botao.addEventListener("click", () => abrir(nota, i + 1));
    const lugar = [nota.elemento, nota.opcao].filter(Boolean).join(" ");
    feita.append(criar("span", i + 1 + ". " + nota.titulo + " (" + lugar + ")"), criar("b", recibo.comImagens(nota.texto, nota.quantas)), nota.pendente ? recibo.naoSaiu(nota.pendente) : recibo.passos(nota.passos, true), botao);
    return feita;
  }

  function lista(decisoes) {
    return decisoes.flatMap((d) => todas(d).map((n) => ({ ...n, titulo: d.titulo })));
  }

  globalThis.notas = { ondeTocou, presas, todas, pinos, linha, lista };
})();

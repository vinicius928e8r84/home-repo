"use strict";

(() => {
  const doc = globalThis.document;
  const { criar } = globalThis.visual;
  const { envio, recibo } = globalThis;
  const alvo = (id) => doc.getElementById(id);
  const TRECHO = 80;
  let ligado = false;
  let aoTocar = () => {};

  function ligar(sim, fazer) {
    ligado = sim;
    if (fazer) aoTocar = fazer;
    alvo("modo").hidden = !sim;
    doc.body.classList.toggle("anotando", sim);
  }

  function ondeTocou(evento) {
    const caixa = evento.target.closest("[data-anota]") || alvo("slide");
    const r = caixa.getBoundingClientRect();
    const trecho = (evento.target.textContent || evento.target.alt || "").trim().slice(0, TRECHO);
    return { elemento: caixa.dataset.anota || "tela", opcao: caixa.dataset.opcao || "", trecho, x: (evento.clientX - r.left) / r.width, y: (evento.clientY - r.top) / r.height };
  }

  function capturar(evento) {
    if (!ligado || evento.target.closest("#modo, .cv-casa, #folha, .ferramentas, .abas")) return;
    evento.preventDefault();
    evento.stopPropagation();
    if (evento.type !== "click") return;
    const onde = ondeTocou(evento);
    ligar(false);
    aoTocar(onde);
  }

  function pendentes(id) {
    return envio.fila().filter((i) => i.tipo === "nota" && i.corpo.id === id).map((i) => ({ ...i.corpo, pendente: i }));
  }

  function todas(d) {
    const naFila = pendentes(d.id);
    const eventos = new Set(naFila.map((n) => n.evento));
    return [...(d.notas || []).filter((n) => !eventos.has(n.evento)), ...naFila];
  }

  function caixaDa(nota) {
    return [...doc.querySelectorAll("[data-anota]")].find((c) => c.dataset.anota === nota.elemento && (c.dataset.opcao || "") === (nota.opcao || "")) || alvo("slide");
  }

  function pino(nota, i, abrir) {
    const r = caixaDa(nota).getBoundingClientRect();
    if (!r.width) return null;
    const feito = criar("button", String(i + 1), "pino" + (nota.pendente ? " nao" : ""));
    feito.type = "button";
    feito.setAttribute("aria-label", "Nota " + (i + 1) + ": " + nota.texto);
    feito.style.left = r.left + r.width * nota.x + "px";
    feito.style.top = r.top + r.height * nota.y + "px";
    feito.addEventListener("click", () => abrir(nota));
    return feito;
  }

  function pinos(d, abrir) {
    alvo("pinos").replaceChildren(...(d ? todas(d).map((n, i) => pino(n, i, abrir)).filter(Boolean) : []));
  }

  function ver(nota, apagar) {
    const corpo = criar("div", "", "nota-aberta");
    const botao = criar("button", "Apagar nota", "apagar");
    botao.type = "button";
    botao.addEventListener("click", apagar);
    corpo.append(criar("p", nota.texto), nota.pendente ? recibo.naoSaiu(nota.pendente) : recibo.passos(nota.passos, true), botao);
    return corpo;
  }

  for (const tipo of ["pointerdown", "click"]) doc.addEventListener(tipo, capturar, true);
  alvo("modo-sair").addEventListener("click", () => ligar(false));
  globalThis.notas = { ligar, ligado: () => ligado, pinos, ver, todas };
})();

"use strict";

(() => {
  const doc = globalThis.document;
  const CHAVE = "decisoes-fila";
  const NOVA_TENTATIVA_MS = 4000;
  let enviando = false;
  let relogio = 0;
  let ouvinte = () => {};

  function guardado(chave, valor) {
    try {
      if (valor === undefined) return localStorage.getItem(chave) || "";
      if (valor) localStorage.setItem(chave, valor);
      else localStorage.removeItem(chave);
      return valor;
    } catch {
      return null;
    }
  }

  function fila() {
    return JSON.parse(guardado(CHAVE) || "[]");
  }

  function gravarFila(itens) {
    return guardado(CHAVE, itens.length ? JSON.stringify(itens) : "") !== null;
  }

  function novoEvento() {
    return [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  async function pedir(caminho, corpo) {
    const opcoes = corpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) } : {};
    const resposta = await fetch(caminho, { ...opcoes, cache: "no-store", signal: AbortSignal.timeout(15000) });
    const lido = await resposta.json();
    if (resposta.ok) return lido;
    throw Object.assign(new Error(lido.erro), { recusada: resposta.status >= 400 && resposta.status < 500 });
  }

  function motivo(erro) {
    return erro.recusada || !(erro instanceof TypeError || erro.name === "TimeoutError" || erro instanceof SyntaxError) ? erro.message : "sem conexão com a máquina";
  }

  function por(item) {
    const itens = fila();
    const antigo = item.tipo === "resposta" && itens.find((i) => i.tipo === "resposta" && i.corpo.id === item.corpo.id);
    if (antigo) item.corpo.substitui = [...(antigo.corpo.substitui || []), antigo.corpo.evento];
    return gravarFila([...itens.filter((i) => i !== antigo), item]);
  }

  function tirar(evento) {
    gravarFila(fila().filter((i) => i.corpo.evento !== evento));
  }

  function marcar(evento, campos) {
    gravarFila(fila().map((i) => (i.corpo.evento === evento ? { ...i, ...campos } : i)));
  }

  async function mandar(item) {
    try {
      const feito = await pedir(item.caminho, item.corpo);
      tirar(item.corpo.evento);
      return { ok: true, feito };
    } catch (erro) {
      marcar(item.corpo.evento, { falhou: motivo(erro), recusada: Boolean(erro.recusada) });
      return { ok: false, motivo: motivo(erro), recusada: Boolean(erro.recusada) };
    }
  }

  function agendar() {
    clearTimeout(relogio);
    if (fila().some((i) => !i.recusada)) relogio = setTimeout(tentar, NOVA_TENTATIVA_MS);
  }

  async function tentar() {
    if (enviando) return;
    enviando = true;
    let saiu = false;
    try {
      for (const item of fila().filter((i) => !i.recusada)) {
        const volta = await mandar(item);
        saiu = saiu || volta.ok || volta.recusada;
        if (!volta.ok && !volta.recusada) break;
      }
    } finally {
      enviando = false;
      agendar();
    }
    if (saiu) ouvinte();
  }

  async function enviar(item) {
    item.corpo.evento = novoEvento();
    const guardou = por(item);
    while (enviando) await new Promise((pronto) => setTimeout(pronto, 50));
    enviando = true;
    try {
      return { ...(await mandar(item)), guardou, evento: item.corpo.evento };
    } finally {
      enviando = false;
      agendar();
    }
  }

  globalThis.addEventListener("online", tentar);
  doc.addEventListener("visibilitychange", () => { if (!doc.hidden) tentar(); });
  globalThis.envio = { enviar, tentar, fila, tirar, pedir, motivo, guardado, aoSair: (fazer) => { ouvinte = fazer; } };
})();

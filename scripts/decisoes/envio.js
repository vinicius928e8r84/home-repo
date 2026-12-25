"use strict";

(() => {
  const doc = globalThis.document;
  const CHAVE = "decisoes-fila";
  const NOVA_TENTATIVA_MS = 4000;
  const IMAGEM_MS = 15000;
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
    throw Object.assign(new Error(lido.erro), { respondeu: true, recusada: resposta.status >= 400 && resposta.status < 500 });
  }

  function motivo(erro) {
    return erro.respondeu || !(erro instanceof TypeError || erro.name === "TimeoutError" || erro instanceof SyntaxError) ? erro.message : "sem conexão com a máquina";
  }

  function por(item) {
    const itens = fila();
    const deResposta = item.tipo === "resposta";
    const antigo = itens.find((i) => (deResposta ? i.tipo === "resposta" && i.corpo.id === item.corpo.id : i.corpo.evento === item.corpo.evento));
    if (deResposta && antigo) item.corpo.substitui = [...(antigo.corpo.substitui || []), antigo.corpo.evento];
    return gravarFila([...itens.filter((i) => i !== antigo), item]);
  }

  function tirar(evento) {
    gravarFila(fila().filter((i) => i.corpo.evento !== evento));
  }

  function largar(item) {
    gravarFila(fila().filter((i) => i.vez !== item.vez));
  }

  function marcar(item, campos) {
    gravarFila(fila().map((i) => (i.vez === item.vez ? { ...i, ...campos } : i)));
  }

  async function comImagens(item) {
    if (!item.quantas) return item.corpo;
    const demora = new Promise((_, nao) => { setTimeout(() => nao(new TypeError("a imagem ainda está subindo")), IMAGEM_MS); });
    try {
      return { ...item.corpo, imagens: await Promise.race([globalThis.Anexo.enviar(item.chave), demora]) };
    } catch (erro) {
      throw erro.recusa ? Object.assign(new Error("tire a imagem com erro: " + erro.message), { respondeu: true, recusada: true }) : erro;
    }
  }

  async function mandar(item) {
    try {
      const feito = await pedir(item.caminho, await comImagens(item));
      largar(item);
      return { ok: true, feito };
    } catch (erro) {
      const falha = { recusada: Boolean(erro.recusada), respondeu: Boolean(erro.respondeu) };
      marcar(item, { falhou: motivo(erro), ...falha });
      return { ok: false, motivo: motivo(erro), ...falha };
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
        if (!volta.ok && !volta.respondeu) break;
      }
    } finally {
      enviando = false;
      agendar();
    }
    if (saiu) ouvinte();
  }

  async function quieta() {
    while (enviando) await new Promise((pronto) => setTimeout(pronto, 50));
  }

  async function enviar(item) {
    item.vez = novoEvento();
    item.corpo.evento ||= novoEvento();
    const guardou = por(item);
    await quieta();
    enviando = true;
    try {
      const trocada = guardou && item.tipo !== "resposta" && !fila().some((i) => i.vez === item.vez);
      if (trocada) return { ok: true, guardou };
      return { ...(await mandar(item)), guardou, evento: item.corpo.evento };
    } finally {
      enviando = false;
      agendar();
    }
  }

  globalThis.addEventListener("online", tentar);
  doc.addEventListener("visibilitychange", () => { if (!doc.hidden) tentar(); });
  globalThis.envio = { enviar, tentar, quieta, novoEvento, fila, tirar, pedir, motivo, guardado, aoSair: (fazer) => { ouvinte = fazer; } };
})();

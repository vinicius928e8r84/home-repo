"use strict";

(() => {
  const { criar } = globalThis.visual;
  const NA_FILA = "NÃO enviada";

  function hora(iso) {
    return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  }

  function doServidor(passos, inteiro) {
    const caixa = criar("span", "", "passos");
    const mostrar = inteiro ? passos : passos.slice(-1);
    mostrar.forEach((p) => caixa.append(criar("span", p.nome + (inteiro ? " " + hora(p.quando) : " ✓"), "passo")));
    return caixa;
  }

  function naoSaiu(item) {
    const caixa = criar("span", "", "passos");
    caixa.append(criar("span", NA_FILA, "passo nao"));
    const volta = item.recusada ? item.falhou : "Guardada neste aparelho. Tento de novo sozinho";
    caixa.append(criar("span", volta, "porque"));
    return caixa;
  }

  function curto(titulo, passos, pendente) {
    const caixa = criar("span", "", "recibo-curto");
    caixa.append(criar("span", titulo, "qual"), pendente ? criar("span", NA_FILA, "passo nao") : doServidor(passos, false));
    return caixa;
  }

  function comImagens(texto, quantas) {
    return [texto, quantas && (quantas === 1 ? "1 imagem" : quantas + " imagens")].filter(Boolean).join(" + ");
  }

  function linha(r, trocar) {
    const feita = criar("li");
    feita.append(criar("span", r.titulo), criar("b", r.escolha || comImagens(r.resposta.slice(0, 80), r.imagens?.length || r.quantas)), r.pendente ? naoSaiu(r.pendente) : doServidor(r.passos, true));
    const botao = criar("button", "Trocar");
    botao.type = "button";
    botao.setAttribute("aria-label", "Trocar: " + r.titulo);
    botao.addEventListener("click", trocar);
    feita.append(botao);
    return feita;
  }

  function fecho(respostas, notasPresas) {
    const recusadas = notasPresas.filter((i) => i.recusada).length;
    if (recusadas) return { classe: "nao", titulo: recusadas === 1 ? "1 nota recusada" : recusadas + " notas recusadas", fim: "Não tento de novo sozinho. Toque em Mudar, na nota, para corrigir ou apagar." };
    const presas = respostas.filter((r) => r.pendente).length + notasPresas.length;
    if (presas) return { classe: "nao", titulo: presas === 1 ? "1 " + NA_FILA : presas + " NÃO enviadas", fim: "Deixe esta tela aberta. Está guardado neste aparelho e eu tento de novo sozinho." };
    if (!respostas.length) return { classe: "", titulo: "Nada para decidir agora", fim: "" };
    const oQue = respostas.length === 1 ? (respostas[0].escolha || "sua resposta") : respostas.length + " respostas";
    return { classe: "sim", titulo: "Recebido: " + oQue, fim: "Está tudo salvo. Pode fechar." };
  }

  globalThis.recibo = { curto, linha, fecho, passos: doServidor, naoSaiu, comImagens };
})();

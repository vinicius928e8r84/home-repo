"use strict";

(() => {
  const doc = globalThis.document;

  function criar(nome, texto, classe) {
    const feito = doc.createElement(nome);
    if (texto) feito.textContent = texto.replace(/(US\$|R\$) (?=\d)/g, "$1\u00a0");
    if (classe) feito.className = classe;
    return feito;
  }

  function foto(nome, descricao) {
    const feita = criar("img");
    feita.src = "/midia/" + nome;
    feita.alt = descricao;
    feita.draggable = false;
    return feita;
  }

  function numeros(v) {
    const linha = criar("div", "", "numeros");
    linha.style.setProperty("--letras", Math.max(...v.itens.map((item) => item.valor.length)));
    linha.dataset.quantos = v.itens.length;
    v.itens.forEach((item, i) => {
      if (i) linha.append(criar("span", "→", "seta"));
      const caixa = criar("div", "", "numero");
      caixa.append(criar("b", item.valor), criar("span", item.nome));
      linha.append(caixa);
    });
    return linha;
  }

  function placar(v) {
    const linha = criar("div", "", "placar");
    linha.append(criar("b", v.feito + " de " + v.total));
    const casas = criar("div", "", "casas");
    for (let i = 0; i < v.total; i += 1) casas.append(criar("i", "", i < v.feito ? "cheia" : i < v.precisa ? "falta" : ""));
    linha.append(casas, criar("span", "precisava de " + v.precisa));
    return linha;
  }

  function desenhar(v, titulo) {
    const caixa = criar("figure", "", "visual");
    if (v.tipo === "imagem") caixa.append(foto(v.arquivo, titulo));
    else caixa.append(criar("figcaption", v.legenda), v.tipo === "placar" ? placar(v) : numeros(v));
    return caixa;
  }

  globalThis.visual = { criar, foto, desenhar };
})();

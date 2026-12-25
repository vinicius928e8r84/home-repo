"use strict";

(() => {
  const { criar } = globalThis.visual;
  const { lente } = globalThis;
  const TIPOS = ["imagem", "video", "texto"];
  const LADO = globalThis.matchMedia("(min-width: 800px)");

  function tipoDe(d) {
    return TIPOS.find((t) => d.opcoes[0]?.[t]);
  }

  function peca(o, tipo) {
    if (tipo === "texto") return criar("p", o.texto, "peca");
    const feita = criar(tipo === "video" ? "video" : "img", "", "peca");
    feita.src = "/midia/" + o[tipo];
    if (tipo === "video") Object.assign(feita, { playsInline: true, preload: "auto", controls: false });
    else Object.assign(feita, { alt: "Opção " + o.nome, draggable: false });
    return feita;
  }

  function botao(texto, nome, fazer) {
    const feito = criar("button", texto, "ferramenta");
    feito.type = "button";
    feito.setAttribute("aria-label", nome);
    feito.addEventListener("click", fazer);
    return feito;
  }

  function janela(o, tipo) {
    const feita = criar("div", "", "janela");
    const camada = criar("div", "", "camada");
    camada.dataset.anota = "opção";
    camada.dataset.opcao = o.nome;
    camada.append(peca(o, tipo));
    feita.append(camada, criar("span", o.nome, "etiqueta"));
    return feita;
  }

  function aba(o, tipo, ver) {
    const feita = botao("", "Ver " + o.nome, ver);
    feita.className = "aba";
    if (tipo === "imagem") feita.append(peca(o, tipo));
    feita.append(criar("span", o.nome));
    return feita;
  }

  function trocarFilme(de, para) {
    const tocando = !de.paused;
    de.pause();
    if (de !== para) para.currentTime = de.currentTime;
    if (tocando) para.play().catch(() => {});
  }

  function botaoDeTocar(filme, janelas) {
    const feito = botao("▶ Tocar", "Tocar ou parar", () => {
      if (filme().paused) filme().play().catch(() => {});
      else filme().pause();
    });
    for (const j of janelas) {
      for (const nome of ["play", "pause", "ended"]) j.querySelector("video").addEventListener(nome, () => { feito.textContent = filme().paused ? "▶ Tocar" : "❚❚ Parar"; });
    }
    return feito;
  }

  function ligarRoda(palco, janelas, vista, focar) {
    const relativo = lente.ligarDedos(palco, vista, () => janelas[vista.atual]);
    palco.addEventListener("wheel", (e) => {
      const i = janelas.findIndex((j) => j.contains(e.target));
      if (i < 0) return;
      e.preventDefault();
      if (LADO.matches && focar()) vista.atual = i;
      vista.ampliar(e.deltaY < 0 ? 1.2 : 1 / 1.2, relativo(e.clientX, e.clientY));
    }, { passive: false });
  }

  function montar(d, inicial) {
    const tipo = tipoDe(d);
    const [caixa, palco, faixa, barra] = ["comparar tipo-" + tipo, "palco", "abas", "ferramentas"].map((c) => criar("div", "", c));
    const nivel = criar("span", "", "nivel");
    const janelas = d.opcoes.map((o) => janela(o, tipo));
    const abas = d.opcoes.map((o, i) => aba(o, tipo, () => ver(i)));
    const vista = lente.criarVista(Math.max(0, d.opcoes.findIndex((o) => o.nome === inicial)), pintar);
    const filme = (i = vista.atual) => janelas[i].querySelector("video");
    const cheia = () => caixa.classList.contains("ampliada");

    function pintar() {
      janelas.forEach((j, i) => {
        j.classList.toggle("atual", i === vista.atual);
        j.firstChild.style.transform = "translate(" + vista.x * 100 + "%, " + vista.y * 100 + "%) scale(" + vista.escala + ")";
        abas[i].setAttribute("aria-pressed", String(i === vista.atual));
      });
      nivel.textContent = Math.round(vista.escala * 100) + "%";
      caixa.dispatchEvent(new Event("mexeu", { bubbles: true }));
    }

    function ver(i) {
      if (tipo === "video") trocarFilme(filme(), filme(i));
      vista.atual = i;
      pintar();
    }

    function telaCheia() {
      const aberta = caixa.classList.toggle("ampliada");
      cheio.textContent = aberta ? "Sair" : "Tela cheia";
      cheio.setAttribute("aria-label", aberta ? "Sair da tela cheia" : "Tela cheia");
      pintar();
    }

    const cheio = botao("Tela cheia", "Tela cheia", telaCheia);
    ligarRoda(palco, janelas, vista, () => tipo !== "video" && !cheia());
    barra.append(botao("−", "Reduzir", () => vista.ampliar(1 / 1.5)), nivel, botao("+", "Ampliar", () => vista.ampliar(1.5)));
    if (tipo === "video") barra.append(botaoDeTocar(filme, janelas));
    barra.append(cheio);
    faixa.append(...abas);
    palco.append(...janelas);
    caixa.append(faixa, palco, barra);
    pintar();
    return { caixa, ver: (passo) => ver((vista.atual + passo + janelas.length) % janelas.length), cheia, sair: telaCheia };
  }

  globalThis.comparar = { montar, tipoDe };
})();

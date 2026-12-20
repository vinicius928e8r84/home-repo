(function () {
  const window = globalThis;

  let ativo = null;

  function quadros(c, h, voce) {
    const lista = c.quadros;
    const imagem = h("img", { id: "quadro", alt: "Map frame of scene " + c.cena });
    const conta = h("span", { id: "quadro-n" });
    const peca = h("b", { id: "quadro-peca" });
    let n = 0;
    const mostrar = (para) => {
      n = Math.max(0, Math.min(lista.length - 1, para));
      imagem.src = "quadros/" + lista[n].arquivo;
      conta.textContent = "Step " + (n + 1) + " of " + lista.length;
      peca.textContent = lista[n].pecas.join(" + ");
      if (lista[n + 1]) new window.Image().src = "quadros/" + lista[n + 1].arquivo;
    };
    ativo = (d) => mostrar(n + d);
    mostrar(0);
    return h(
      "section",
      { class: "bloco" },
      h("h2", {}, "Scene map"),
      h("figure", { class: "cena-fig" }, h("div", { class: "palco mapa" }, imagem, voce), h("figcaption", {}, conta, " · enters: ", peca)),
      h("p", { class: "apoio" }, h("button", { type: "button", id: "quadro-anterior", class: "elo-botao", onclick: () => mostrar(n - 1) }, "← back"), " ", h("button", { type: "button", id: "quadro-proximo", class: "botao", onclick: () => mostrar(n + 1) }, "next →"), " ", h("kbd", {}, "Alt+→"), " next · ", h("kbd", {}, "Alt+←"), " back. Each frame is the map right after the piece enters."),
    );
  }

  function tela(c, h, voce) {
    return [h("p", { class: "sobre" }, "Scene " + c.cena + " · " + c.quadros.length + " map steps"), h("h1", {}, c.titulo), h("div", { class: "colunas" }, quadros(c, h, voce))];
  }

  function desligar() {
    ativo = null;
  }

  window.document.addEventListener("keydown", (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!d || !ativo || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    ativo(d);
  });

  window.Quadros = { quadros, tela, desligar };
})();

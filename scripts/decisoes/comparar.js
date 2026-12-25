"use strict";

(() => {
  const { criar } = globalThis.visual;
  const PERTO_MAX = 6;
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

  function montar(d, inicial) {
    const tipo = tipoDe(d);
    const vista = { escala: 1, x: 0, y: 0, atual: Math.max(0, d.opcoes.findIndex((o) => o.nome === inicial)) };
    const caixa = criar("section", "", "comparar tipo-" + tipo);
    const janelas = d.opcoes.map((o) => janela(o));
    const palco = criar("div", "", "palco");
    const abas = d.opcoes.map((o, i) => aba(o, i));
    const nivel = criar("span", "", "nivel");
    const dedos = new Map();
    let pinca = null;

    function janela(o) {
      const feita = criar("div", "", "janela");
      const camada = criar("div", "", "camada");
      camada.dataset.anota = "opção";
      camada.dataset.opcao = o.nome;
      camada.append(peca(o, tipo));
      feita.append(camada, criar("span", o.nome, "etiqueta"));
      return feita;
    }

    function aba(o, i) {
      const feita = criar("button", "", "aba");
      feita.type = "button";
      feita.setAttribute("aria-label", "Ver " + o.nome);
      if (tipo === "imagem") feita.append(peca(o, tipo));
      feita.append(criar("span", o.nome));
      feita.addEventListener("click", () => ver(i));
      return feita;
    }

    function pintar() {
      const folga = (vista.escala - 1) / 2;
      vista.x = Math.min(folga, Math.max(-folga, vista.x));
      vista.y = Math.min(folga, Math.max(-folga, vista.y));
      janelas.forEach((j, i) => {
        j.classList.toggle("atual", i === vista.atual);
        j.firstChild.style.transform = "translate(" + vista.x * 100 + "%, " + vista.y * 100 + "%) scale(" + vista.escala + ")";
        abas[i].setAttribute("aria-pressed", String(i === vista.atual));
      });
      nivel.textContent = Math.round(vista.escala * 100) + "%";
      caixa.dispatchEvent(new Event("mexeu", { bubbles: true }));
    }

    function filmes() {
      return janelas.map((j) => j.querySelector("video"));
    }

    function ver(i) {
      if (tipo === "video") {
        const [de, para] = [filmes()[vista.atual], filmes()[i]];
        const tocando = !de.paused;
        de.pause();
        if (de !== para) para.currentTime = de.currentTime;
        if (tocando) para.play().catch(() => {});
      }
      vista.atual = i;
      pintar();
    }

    function tocarOuParar() {
      const filme = filmes()[vista.atual];
      if (filme.paused) filme.play().catch(() => {});
      else filme.pause();
    }

    function ampliar(vezes, ponto) {
      const antes = vista.escala;
      vista.escala = Math.min(PERTO_MAX, Math.max(1, antes * vezes));
      const razao = vista.escala / antes;
      const { x, y } = ponto || { x: 0, y: 0 };
      vista.x = x + (vista.x - x) * razao;
      vista.y = y + (vista.y - y) * razao;
      pintar();
    }

    function relativo(x, y) {
      const onde = janelas[vista.atual].getBoundingClientRect();
      return { x: (x - onde.left) / onde.width - 0.5, y: (y - onde.top) / onde.height - 0.5 };
    }

    function medirPinca() {
      const [a, b] = [...dedos.values()];
      return { longe: Math.hypot(a.x - b.x, a.y - b.y), meio: relativo((a.x + b.x) / 2, (a.y + b.y) / 2) };
    }

    function arrastar(antes, evento, onde) {
      vista.x += (evento.clientX - antes.x) / onde.width;
      vista.y += (evento.clientY - antes.y) / onde.height;
      pintar();
    }

    function mover(evento) {
      const antes = dedos.get(evento.pointerId);
      if (!antes) return;
      dedos.set(evento.pointerId, { x: evento.clientX, y: evento.clientY });
      if (dedos.size === 1 && vista.escala > 1) arrastar(antes, evento, janelas[vista.atual].getBoundingClientRect());
      if (dedos.size !== 2) return;
      const nova = medirPinca();
      if (pinca) ampliar(nova.longe / pinca.longe, nova.meio);
      pinca = nova;
    }

    function largar(evento) {
      dedos.delete(evento.pointerId);
      pinca = null;
    }

    function telaCheia() {
      const cheia = caixa.classList.toggle("ampliada");
      cheio.textContent = cheia ? "Sair da tela cheia" : "Tela cheia";
      cheio.setAttribute("aria-label", cheio.textContent);
      pintar();
    }

    palco.addEventListener("pointerdown", (e) => { if (dedos.size < 2) dedos.set(e.pointerId, { x: e.clientX, y: e.clientY }); });
    palco.addEventListener("pointermove", mover);
    for (const fim of ["pointerup", "pointercancel", "pointerleave"]) palco.addEventListener(fim, largar);
    palco.addEventListener("wheel", (e) => {
      const i = janelas.findIndex((j) => j.contains(e.target));
      if (i < 0) return;
      e.preventDefault();
      if (LADO.matches && tipo !== "video" && !caixa.classList.contains("ampliada")) vista.atual = i;
      ampliar(e.deltaY < 0 ? 1.2 : 1 / 1.2, relativo(e.clientX, e.clientY));
    }, { passive: false });
    const cheio = botao("Tela cheia", "Tela cheia", telaCheia);
    const barra = criar("div", "", "ferramentas");
    barra.append(botao("−", "Reduzir", () => ampliar(1 / 1.5)), nivel, botao("+", "Ampliar", () => ampliar(1.5)));
    if (tipo === "video") barra.append(botao("▶ / ❚❚", "Tocar ou parar", tocarOuParar));
    barra.append(cheio);
    const faixa = criar("div", "", "abas");
    faixa.append(...abas);
    palco.append(...janelas);
    caixa.append(faixa, palco, barra);
    pintar();
    return { caixa, ver: (passo) => ver((vista.atual + passo + janelas.length) % janelas.length), cheia: () => caixa.classList.contains("ampliada"), sair: telaCheia };
  }

  globalThis.comparar = { montar, tipoDe };
})();

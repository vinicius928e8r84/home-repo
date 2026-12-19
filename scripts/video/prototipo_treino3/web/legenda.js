(function () {
  const window = globalThis;
  const { document } = window;
  const MIN_PX = 22;
  let faixa = null;
  let atual = null;

  function larguraDe(texto) {
    const prova = faixa.firstElementChild;
    prova.textContent = texto;
    const largura = prova.getBoundingClientRect().width;
    prova.textContent = "";
    return largura;
  }

  function cabe(palavras) {
    return larguraDe(palavras.join(" ")) <= faixa.clientWidth - 8;
  }

  function respiros(f) {
    const saida = new Set();
    let n = 0;
    for (const x of f.itens) {
      if ("t" in x) n += 1;
      else if ("pausa" in x && n) saida.add(n - 1);
    }
    return saida;
  }

  function corte(palavras, de, pausas) {
    const meio = palavras.length / 2;
    let melhor = Math.max(1, Math.floor(meio));
    let nota = Infinity;
    for (let i = 1; i < palavras.length; i += 1) {
      const pontuada = /[,;:.!?]$/.test(palavras[i - 1]) || pausas.has(de + i - 1);
      const d = Math.abs(i - meio) + (pontuada ? 0 : palavras.length);
      if (d < nota) {
        nota = d;
        melhor = i;
      }
    }
    return melhor;
  }

  function dividir(palavras, de, pausas) {
    if (palavras.length < 2 || cabe(palavras)) return [{ de, ate: de + palavras.length }];
    const i = corte(palavras, de, pausas);
    return dividir(palavras.slice(0, i), de, pausas).concat(dividir(palavras.slice(i), de + i, pausas));
  }

  function pedacos(f, textos) {
    return dividir(textos, 0, respiros(f));
  }

  function montar(alvo) {
    faixa = alvo;
    faixa.replaceChildren(document.createElement("span"), document.createElement("p"));
    faixa.firstElementChild.className = "prova";
    faixa.lastElementChild.className = "linha";
  }

  function mostrar(f, textos, i) {
    const lista = api.pedacos(f, textos);
    const p = lista.find((x) => i >= x.de && i < x.ate) || lista[0];
    const linha = faixa.lastElementChild;
    linha.replaceChildren();
    textos.slice(p.de, p.ate).forEach((t, n) => {
      const w = document.createElement("span");
      w.textContent = t;
      w.className = p.de + n === i ? "agora" : "";
      linha.append(w, " ");
    });
    atual = { f: f.id, de: p.de, ate: p.ate };
  }

  const api = { MIN_PX, montar, mostrar, pedacos, atual: () => atual };
  window.Legenda = api;
})();

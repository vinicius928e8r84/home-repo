(function () {
  const window = globalThis;
  const document = window.document;
  const CLASSES = { tonica: "ton", flap: "flap", trava: "trava" };

  function no(doc, tag, classe, texto) {
    const e = doc.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function palavra(doc, item) {
    const w = no(doc, "span", "p" + (item.fraca ? " fraca" : "") + (item.forte ? " forte" : ""));
    for (const [tipo, texto] of item.p) {
      if (tipo === "") w.append(texto);
      else if (tipo === "some") w.append(no(doc, "span", "some", "(" + texto + ")"));
      else w.append(no(doc, "span", CLASSES[tipo], texto));
    }
    return w;
  }

  function ligacao(doc, l, item, grupo) {
    const elo = no(doc, "span", "elo");
    if (item.elo) elo.append(no(doc, "i", "", item.elo));
    if (item.elo.length > 1) elo.style.width = (item.elo.length * 0.28 + 0.2).toFixed(2) + "em";
    const destino = grupo || l.appendChild(no(doc, "span", "w"));
    destino.append(elo);
    return destino;
  }

  function novoGrupo(doc, l, grupo) {
    if (grupo) l.append(" ");
    return l.appendChild(no(doc, "span", "w"));
  }

  function sinal(doc, item) {
    if ("pausa" in item) return no(doc, "span", "pausa", item.pausa === "longa" ? "//" : "/");
    if ("seta" in item) return no(doc, "span", "seta", item.seta === "sobe" ? "↗" : "↘");
    if ("peca" in item) return no(doc, "span", "peca", "→ " + item.peca);
    return null;
  }

  function linha(itens, doc) {
    doc = doc || document;
    const l = no(doc, "span", "linha");
    let grupo = null;
    for (const item of itens) {
      if (!("t" in item)) {
        const marca = sinal(doc, item);
        if (marca) l.append(marca);
        continue;
      }
      grupo = "elo" in item ? ligacao(doc, l, item, grupo) : novoGrupo(doc, l, grupo);
      grupo.append(palavra(doc, item));
    }
    return l;
  }

  window.Marcas = { linha, no };
})();

(function () {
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

  function linha(itens, doc) {
    doc = doc || document;
    const l = no(doc, "span", "linha");
    let grupo = null;
    for (const item of itens) {
      if ("t" in item) {
        if ("elo" in item) {
          const elo = no(doc, "span", "elo");
          if (item.elo) elo.append(no(doc, "i", "", item.elo));
          if (item.elo.length > 1) elo.style.width = (item.elo.length * 0.28 + 0.2).toFixed(2) + "em";
          if (!grupo) grupo = l.appendChild(no(doc, "span", "w"));
          grupo.append(elo);
        } else {
          if (grupo) l.append(" ");
          grupo = l.appendChild(no(doc, "span", "w"));
        }
        grupo.append(palavra(doc, item));
      } else if ("pausa" in item) l.append(no(doc, "span", "pausa", item.pausa === "longa" ? "//" : "/"));
      else if ("seta" in item) l.append(no(doc, "span", "seta", item.seta === "sobe" ? "↗" : "↘"));
      else if ("peca" in item) l.append(no(doc, "span", "peca", "→ " + item.peca));
    }
    return l;
  }

  window.Marcas = { linha, no };
})();

(function () {
  const window = globalThis;
  const no = window.Marcas.no;

  function resumo(feitos, total) {
    if (feitos === total) return "All " + total + " covered: this pass is done.";
    return feitos + " of " + total + " covered. Missed one that matters? R starts pass 3 again.";
  }

  function ver(doc, itens) {
    const ul = no(doc, "ul", "cobrir");
    for (const item of itens) ul.append(no(doc, "li", "", item.texto));
    return ul;
  }

  function marcar(doc, itens) {
    const caixa = no(doc, "div", "cobrir-fim");
    const ul = caixa.appendChild(no(doc, "ul", "cobrir marcar"));
    const conta = caixa.appendChild(no(doc, "p", "cobrir-conta", resumo(0, itens.length)));
    conta.setAttribute("role", "status");
    for (const item of itens) {
      const b = ul.appendChild(no(doc, "li")).appendChild(no(doc, "button", "", item.texto));
      b.type = "button";
      b.dataset.cobrir = item.id;
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
        const feitos = ul.querySelectorAll('[aria-pressed="true"]').length;
        conta.textContent = resumo(feitos, itens.length);
        conta.classList.toggle("tudo", feitos === itens.length);
      });
    }
    return caixa;
  }

  window.Cobrir = { ver, marcar, resumo };
})();

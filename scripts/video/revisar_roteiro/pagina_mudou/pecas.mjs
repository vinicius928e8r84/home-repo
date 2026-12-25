const NOMES = { tela: "Na tela", fala: "Fala", fazer: "Fazer", ponte: "Ponte", pedido: "Pedido ao agente" };
const TIPOS = { cortar: "você mandou cortar", nota: "sua nota", diria: "você diria assim", "nao-entendi": "você não entendeu" };

export function el(tag, classe = "", ...dentro) {
  const e = globalThis.document.createElement(tag);
  if (classe) e.className = classe;
  e.append(...dentro.filter((d) => d !== null && d !== ""));
  return e;
}

export function anota(e, onde) {
  e.dataset.anota = onde;
  return e;
}

export function botao(texto, classe, fazer) {
  const b = el("button", classe, texto);
  b.type = "button";
  b.addEventListener("click", fazer);
  return b;
}

export function rico(texto) {
  return texto.split(/(`[^`]+`|\*\*[^*]+\*\*)/).filter(Boolean).map((p) => {
    if (p.startsWith("`")) return el("code", "", p.slice(1, -1));
    return p.startsWith("**") ? el("b", "", p.slice(2, -2)) : p;
  });
}

export function frase(item, marcarMudanca) {
  const e = el("div", "fala" + (marcarMudanca && item.mudou ? " mudou" : ""));
  if (item.en) e.append(el("p", "en", ...rico(item.en)));
  if (item.pt) e.append(el("p", item.en ? "pt" : "en", ...rico(item.pt)));
  return anota(e, item.id);
}

export function partes(cena, so, marcarMudanca) {
  return cena.partes.flatMap((parte) => {
    const itens = so ? parte.itens.filter((i) => so.includes(i.id)) : parte.itens;
    return itens.length ? [el("section", "parte", el("h3", "", NOMES[parte.tipo] || parte.tipo), ...itens.map((i) => frase(i, marcarMudanca)))] : [];
  });
}

function sua(nota) {
  const e = el("div", "fala", el("h3", "", "Nota " + nota.n + ": " + (TIPOS[nota.tipo] || nota.tipo)));
  if (nota.trecho) e.append(el("p", "trecho" + (nota.tipo === "cortar" ? " cortado" : ""), nota.trecho));
  if (nota.texto) e.append(el("p", "dita", nota.texto));
  return e;
}

export function cartao(c, cenas) {
  const donas = [...new Set(c.itens.map((i) => i.slice(0, i.lastIndexOf("/"))))].map((id) => cenas.get(id));
  const nova = el("div", "nova", anota(el("p", "como", "Como ficou: ", ...rico(c.mudou)), "nota-" + c.notas[0].n));
  if (c.resposta) nova.append(el("p", "", ...rico(c.resposta)));
  for (const dona of donas) {
    if (dona.id !== c.cena) nova.append(el("p", "pt", "Está na cena “" + dona.pt + "”"));
    nova.append(...partes(dona, c.itens, false));
  }
  return el("article", "cartao", el("div", "sua", ...c.notas.map(sua)), nova);
}

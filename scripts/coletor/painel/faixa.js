"use strict";
(() => {
  const { document } = globalThis;
  const folha = document.createElement("link");
  folha.rel = "stylesheet";
  folha.href = "/coletor/estilo.css";
  document.head.append(folha);
  const faixa = document.createElement("a");
  faixa.id = "coletor-faixa";
  faixa.href = "/coletor";
  document.body.prepend(faixa);
  const semLeitura = { cor: "vermelho", texto: "Coletor: não consegui ler o estado." };
  async function ver() {
    const x = await fetch("/coletor/faixa.json", { cache: "no-store" })
      .then((resposta) => (resposta.ok ? resposta.json() : semLeitura))
      .catch(() => semLeitura);
    faixa.className = x.cor;
    faixa.textContent = x.texto;
  }
  ver();
  setInterval(ver, 60000);
})();

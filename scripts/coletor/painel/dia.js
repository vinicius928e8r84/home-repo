"use strict";
(() => {
  const { document } = globalThis;
  async function tocar(botao) {
    const item = botao.closest("li");
    const botoes = item.querySelectorAll("button");
    const aviso = item.querySelector("[role=status]");
    botoes.forEach((b) => (b.disabled = true));
    aviso.textContent = "Guardando…";
    const { ok, frase } = await fetch("/coletor/dia/acao", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acao: botao.dataset.acao, id: botao.dataset.id, texto: item.querySelector("textarea")?.value }),
    })
      .then(async (resposta) => ({ ok: resposta.ok, frase: (await resposta.json()).frase }))
      .catch(() => ({ ok: false, frase: "Não consegui guardar agora. Tente de novo." }));
    aviso.textContent = frase;
    if (!ok) botoes.forEach((b) => (b.disabled = false));
  }
  document.querySelectorAll("button[data-acao]").forEach((botao) => {
    botao.addEventListener("click", () => tocar(botao));
  });
})();

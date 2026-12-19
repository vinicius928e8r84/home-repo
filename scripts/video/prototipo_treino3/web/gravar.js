(function () {
  const window = globalThis;
  const { document, MediaRecorder, Audio } = window;
  const ROTA = "/api/tentativa";
  const CLASSES = ["ouvi-faltou", "ouvi-trocada", "ouvi-fraca"];
  const no = (tag, classe, texto) => window.Marcas.no(document, tag, classe, texto);
  const s = { fase: "", desde: 0, espera: 0, costuma: 0, erro: "", take: null };
  let gravador = null;
  let fluxo = null;
  let pedacos = [];
  let relogio = null;
  let tocador = null;
  let avisar = () => {};

  function falhar(texto) {
    clearInterval(relogio);
    Object.assign(s, { fase: "", erro: texto });
    avisar(false);
  }

  async function comecar(alvo) {
    s.erro = "";
    try {
      fluxo = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (erro) {
      return falhar("The microphone is blocked. Allow it for this page, then press R again.");
    }
    pedacos = [];
    gravador = new MediaRecorder(fluxo);
    gravador.addEventListener("dataavailable", (ev) => pedacos.push(ev.data));
    gravador.addEventListener("stop", () => enviar(alvo, new Blob(pedacos, { type: gravador.mimeType })));
    gravador.start();
    Object.assign(s, { fase: "gravando", desde: Date.now() });
    relogio = setInterval(() => avisar(false), 500);
    avisar(false);
  }

  function parar() {
    clearInterval(relogio);
    gravador.stop();
    for (const faixa of fluxo.getTracks()) faixa.stop();
  }

  async function resposta(pedido) {
    const r = await pedido;
    const corpo = await r.json();
    if (!r.ok) throw new Error(corpo.erro || "the server answered " + r.status);
    return corpo;
  }

  async function enviar(alvo, blob) {
    Object.assign(s, { fase: "ouvindo", espera: 0 });
    avisar(false);
    try {
      const pedido = ROTA + "?passo=" + alvo.passo + "&partes=" + encodeURIComponent(alvo.partes);
      const { id } = await resposta(fetch(pedido, { method: "POST", body: blob }));
      for (;;) {
        const estado = await esperar(id);
        if (estado.estado !== "pronto") continue;
        guardar(alvo, blob, estado);
        return avisar(true);
      }
    } catch (erro) {
      falhar("The take was not compared: " + erro.message);
    }
  }

  async function esperar(id) {
    await new Promise((ok) => setTimeout(ok, 1000));
    const estado = await resposta(fetch(ROTA + "?id=" + encodeURIComponent(id)));
    Object.assign(s, { espera: estado.ha_s || 0, costuma: estado.costuma_s || 0 });
    if (estado.estado === "erro") throw new Error(estado.erro);
    if (estado.estado !== "pronto") avisar(false);
    return estado;
  }

  function guardar(alvo, blob, estado) {
    if (s.take) URL.revokeObjectURL(s.take.som);
    Object.assign(s, { fase: "", take: { chave: alvo.chave, nome: alvo.nome, som: URL.createObjectURL(blob), r: estado.resultado } });
  }

  function alternar(alvo) {
    if (s.fase === "gravando") parar();
    else if (s.fase === "") comecar(alvo);
  }

  function texto() {
    if (s.fase === "gravando") {
      const t = Math.floor((Date.now() - s.desde) / 1000);
      return "● Recording " + Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0") + " · R stops and compares";
    }
    if (s.fase === "ouvindo") return "Listening to your take… " + Math.round(s.espera) + " s" + (s.costuma ? " (usually " + Math.round(s.costuma) + " s)" : "");
    return s.erro;
  }

  function ouvirTake(b) {
    if (tocador) {
      tocador.pause();
      tocador = null;
      b.textContent = "▶ Play my take";
      return;
    }
    tocador = new Audio(s.take.som);
    tocador.addEventListener("ended", () => ouvirTake(b));
    tocador.play();
    b.textContent = "■ Stop my take";
  }

  function lista(caixa, nome, itens) {
    if (!itens.length) return;
    const p = caixa.appendChild(no("p", "take-lista"));
    p.append(no("b", "", nome + " (" + itens.length + "): "), itens.join(", "));
  }

  function painel(caixa, limpar) {
    const { r, nome } = s.take;
    const c = r.conta;
    const de = (estado) => r.palavras.filter((p) => p.estado === estado);
    const titulo = c.clara === c.total ? "Every word heard. Clean take." : c.clara + " of " + c.total + " words heard clearly";
    caixa.replaceChildren(no("p", "sobre", "Your take · " + nome + " · compared in " + r.segundos + " s"), no("h2", "", titulo));
    lista(caixa, "Missed", de("faltou").map((p) => p.t));
    lista(caixa, "Heard as something else", de("trocada").map((p) => p.t + " → “" + p.dito + "”"));
    lista(caixa, "Unclear", de("fraca").map((p) => p.t));
    lista(caixa, "Extra words", r.a_mais);
    const botoes = caixa.appendChild(no("p", "take-botoes"));
    const ouvir = botoes.appendChild(no("button", "", "▶ Play my take"));
    const fora = botoes.appendChild(no("button", "", "Clear"));
    ouvir.type = fora.type = "button";
    ouvir.addEventListener("click", () => ouvirTake(ouvir));
    fora.addEventListener("click", limpar);
  }

  function marcar(w, p) {
    if (!w || p.estado === "clara") return;
    const dica = { faltou: "Missed in your take", trocada: "Heard as “" + p.dito + "”" };
    w.classList.add("ouvi-" + p.estado);
    w.title = dica[p.estado] || "Unclear in your take";
  }

  function limparMarcas(palavras) {
    for (const w of palavras.values()) {
      w.classList.remove(...CLASSES);
      w.removeAttribute("title");
    }
    if (tocador) tocador.pause();
    tocador = null;
  }

  function pintar(palavras, caixa, chave) {
    limparMarcas(palavras);
    caixa.hidden = !s.take || s.take.chave !== chave;
    if (caixa.hidden) return;
    for (const p of s.take.r.palavras) marcar(palavras.get(p.frase + ":" + p.i), p);
    painel(caixa, () => {
      s.take = null;
      avisar(true);
    });
  }

  window.Gravar = {
    alternar,
    texto,
    pintar,
    fase: () => s.fase,
    falhou: () => s.fase === "" && s.erro !== "",
    ouvir: (fn) => {
      avisar = fn;
    },
  };
})();

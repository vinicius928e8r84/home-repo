(function () {
  const window = globalThis;
  const { requestAnimationFrame, cancelAnimationFrame } = window;
  const RAMPA_S = 0.008;
  const ANTECEDENCIA_S = 0.06;
  let ctx = null;
  let atual = null;
  const prontos = new Map();

  function contexto() {
    if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
    return ctx;
  }

  function carregar(url) {
    if (!prontos.has(url)) {
      const pedido = fetch(url)
        .then((r) => {
          if (!r.ok) throw new Error("The audio " + url + " did not load (" + r.status + ").");
          return r.arrayBuffer();
        })
        .then((dados) => contexto().decodeAudioData(dados));
      pedido.catch(() => prontos.delete(url));
      prontos.set(url, pedido);
    }
    return prontos.get(url);
  }

  function parar() {
    if (!atual) return;
    const velho = atual;
    atual = null;
    cancelAnimationFrame(velho.quadro);
    clearTimeout(velho.espera);
    for (const fonte of velho.fontes) {
      fonte.onended = null;
      try { fonte.stop(); } catch (erro) { void erro; }
    }
    velho.ao.passar(null);
    velho.ao.parar();
  }

  function agendar(vez, sons, quando) {
    const c = contexto();
    let t = quando;
    vez.fontes = [];
    vez.marcas = [];
    vez.trechos.forEach((trecho, n) => {
      const dura = trecho.ate - trecho.de;
      const fonte = c.createBufferSource();
      const ganho = c.createGain();
      fonte.buffer = sons[n];
      ganho.gain.setValueAtTime(0, t);
      ganho.gain.linearRampToValueAtTime(1, t + RAMPA_S);
      ganho.gain.setValueAtTime(1, Math.max(t + RAMPA_S, t + dura - RAMPA_S));
      ganho.gain.linearRampToValueAtTime(0, t + dura);
      fonte.connect(ganho).connect(c.destination);
      fonte.start(t, trecho.de, dura);
      vez.fontes.push(fonte);
      for (const m of trecho.marcas) vez.marcas.push({ de: t + m.de - trecho.de, ate: t + m.ate - trecho.de, chave: m.chave });
      t += dura + (n + 1 < vez.trechos.length ? trecho.folga : 0);
    });
    vez.inicio = quando;
    vez.fim = t;
    vez.fontes[vez.fontes.length - 1].onended = () => {
      if (atual !== vez) return;
      if (vez.repetir === null) return parar();
      vez.ao.volta();
      const pausa = vez.repetir === "eco" ? vez.fim - vez.inicio + 0.3 : 0.5;
      agendar(vez, sons, Math.max(c.currentTime + ANTECEDENCIA_S, vez.fim + pausa));
    };
  }

  function seguir(vez) {
    const agora = contexto().currentTime;
    const marca = vez.marcas.find((m) => agora >= m.de && agora < m.ate);
    const chave = marca ? marca.chave : null;
    if (chave !== vez.ultima) {
      vez.ultima = chave;
      vez.ao.passar(chave);
    }
    if (agora >= vez.inicio && agora < vez.fim && vez.visto !== undefined) vez.ao.tempo(agora - vez.visto);
    vez.visto = agora;
    vez.quadro = requestAnimationFrame(() => atual === vez && seguir(vez));
  }

  function tocar(trechos, repetir, ao) {
    parar();
    const nada = () => {};
    const vez = { trechos, repetir, ao: Object.assign({ passar: nada, parar: nada, volta: nada, tempo: nada, erro: nada }, ao), fontes: [], marcas: [], ultima: null };
    atual = vez;
    const c = contexto();
    const acordar = c.state === "suspended" ? c.resume() : Promise.resolve();
    Promise.all([acordar, ...trechos.map((t) => carregar(t.url))])
      .then(([, ...sons]) => {
        if (atual !== vez) return;
        agendar(vez, sons, c.currentTime + ANTECEDENCIA_S);
        seguir(vez);
      })
      .catch((erro) => {
        if (atual !== vez) return;
        parar();
        vez.ao.erro(erro.message || "The audio did not play.");
      });
    return vez;
  }

  window.Som = { tocar, parar, carregar, tocando: () => atual !== null, repetir: (modo) => { if (atual) atual.repetir = modo; } };
})();

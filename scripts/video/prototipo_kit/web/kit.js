(function () {
  const window = globalThis;
  const { document, history, location } = window;
  const K = window.KIT;
  const M = window.Marcas;
  const CHAVE = "kit-bloco-d-notas";
  const DESEMPATE = "Take tie-break: the most natural and spontaneous one";
  const PERGUNTAS = [
    { id: "esforco", nome: "effort", titulo: "Effort for this scene", ajuda: "1 light · 5 exhausting", opcoes: ["1", "2", "3", "4", "5"] },
    { id: "eu", nome: "is it me talking?", ajuda: "in the best of the three", opcoes: ["yes", "no"], fim: true },
  ];
  const ITENS = PERGUNTAS.flatMap((p) => K.cenas.map((c) => ({ cena: c.cena, pergunta: p, fim: Boolean(p.fim), texto: "Scene " + c.cena + " · " + p.nome, chave: c.cena + "-" + p.id })));
  const $ = (id) => document.getElementById(id);
  const FAIXA = (window.isSecureContext || !K.endereco ? "" : K.endereco) + "faixa.html?cena=";
  let notas = lerNotas();
  let aba = null;
  let som = null;
  let audio = null;
  const trilhas = new Map();

  function atributo(e, k, v) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }

  function h(tag, attrs, ...filhos) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) atributo(e, k, v);
    for (const f of filhos.flat(Infinity)) if (f != null && f !== false) e.append(f);
    return e;
  }

  function lerNotas() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE)) || {};
    } catch (erro) {
      return {};
    }
  }

  function guardarNotas() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify(notas));
    } catch (erro) {
      return;
    }
  }

  function pendentes(fim) {
    return ITENS.filter((i) => !(i.chave in notas) && (fim == null || i.fim === fim));
  }

  function tempo(s) {
    return s >= 60 ? Math.floor(s / 60) + " min " + Math.round(s % 60) + " s" : Math.round(s) + " s";
  }

  function parar() {
    if (!som) return;
    clearTimeout(som.espera);
    if (som.fonte) {
      som.fonte.onended = null;
      som.fonte.stop();
    }
    som.botao.classList.remove("tocando");
    som = null;
  }

  function trilha(caminho) {
    if (!trilhas.has(caminho)) {
      const pedido = fetch(caminho)
        .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
        .then((b) => audio.decodeAudioData(b));
      pedido.catch(() => trilhas.delete(caminho));
      trilhas.set(caminho, pedido);
    }
    return trilhas.get(caminho);
  }

  async function tocar(termo, modo, botao) {
    const mesmo = som && som.botao === botao;
    parar();
    if (mesmo) return;
    audio = audio || new window.AudioContext();
    const eu = (som = { botao });
    botao.classList.add("tocando");
    botao.classList.remove("falhou");
    let dados;
    try {
      await audio.resume();
      dados = await trilha(termo.audio);
    } catch (erro) {
      if (som === eu) parar();
      botao.classList.add("falhou");
      botao.title = "The audio did not load. Try again.";
      return;
    }
    const inteira = modo === "frase";
    const ini = inteira ? 0 : Math.max(0, termo.ini - 0.06);
    const dura = inteira ? dados.duration : Math.min(dados.duration, termo.fim + 0.08) - ini;
    const uma = () => {
      if (som !== eu) return;
      const fonte = audio.createBufferSource();
      const volume = audio.createGain();
      const t = audio.currentTime;
      fonte.buffer = dados;
      fonte.connect(volume).connect(audio.destination);
      if (!inteira) {
        volume.gain.setValueAtTime(0, t);
        volume.gain.linearRampToValueAtTime(1, t + 0.02);
        volume.gain.setValueAtTime(1, t + dura - 0.03);
        volume.gain.linearRampToValueAtTime(0, t + dura);
      }
      fonte.onended = () => {
        if (som !== eu) return;
        eu.fonte = null;
        if (modo === "laco") eu.espera = setTimeout(uma, 700 + dura * 1000);
        else parar();
      };
      eu.fonte = fonte;
      fonte.start(t, ini, dura);
    };
    uma();
  }

  function termos(c) {
    const lista = c.termos.map((t) =>
      h(
        "li",
        { class: "termo" },
        h("div", { class: "termo-topo" }, h("strong", {}, t.palavra), t.respell && h("code", {}, t.respell)),
        t.tip && h("p", { class: "dica" }, t.tip),
        h("p", { class: "prova" }, t.prova),
        h(
          "div",
          { class: "sons" },
          h("button", { type: "button", class: "som", onclick: (e) => tocar(t, "palavra", e.currentTarget) }, "▶ word"),
          h("button", { type: "button", class: "som", onclick: (e) => tocar(t, "laco", e.currentTarget) }, "↻ on loop"),
          h("button", { type: "button", class: "som", onclick: (e) => tocar(t, "frase", e.currentTarget) }, "▶ in the sentence"),
        ),
      ),
    );
    return h(
      "section",
      { class: "bloco", id: "termos" },
      h("h2", {}, "Hard terms"),
      h("p", { class: "apoio" }, "The ones the log shows wrong in this scene, three at most. Audio of the model voice from the practice page."),
      h("ul", { class: "termos" }, lista),
    );
  }

  function inset() {
    return h("span", { class: "voce" }, h("i", {}), "you");
  }

  function figura(c) {
    const palco = h("div", { class: "palco " + c.figura });
    if (c.figura === "mapa") {
      const m = c.mapa;
      palco.append(h("img", { src: m.imagem, alt: "Map frame of scene " + c.cena, loading: "lazy" }));
      m.pecas.forEach((p, n) =>
        p.caixas.forEach(([x, y, w, a], k) =>
          palco.append(
            h("span", { class: "caixa", style: `left:${(x / m.largura) * 100}%;top:${(y / m.altura) * 100}%;width:${(w / m.largura) * 100}%;height:${(a / m.altura) * 100}%` }, k === 0 && h("b", {}, String(n + 1))),
          ),
        ),
      );
    } else if (c.figura === "navegador") {
      palco.append(h("span", { class: "zona navegador" }, "Opera · Lavish page"));
    } else {
      palco.append(h("span", { class: "zona pastas" }, "folders"), h("span", { class: "zona editor" }, "editor"), h("span", { class: "zona terminal" }, "terminal · Claude Code"));
      for (const [n, x, y] of c.pinos) palco.append(h("span", { class: "pino", style: `left:${(x / 1920) * 100}%;top:${(y / 1080) * 100}%` }, String(n)));
    }
    palco.append(inset());
    const legenda =
      c.figura === "mapa"
        ? h(
            "ol",
            { class: "pecas" },
            h("li", {}, h("span", { class: "peca-nome" }, c.mapa.inicio), h("span", { class: "deixa" }, "the title: on screen from the start")),
            c.mapa.pecas.map((p) => h("li", {}, h("span", { class: "peca-nome" }, p.nome), p.deixa ? h("span", { class: "deixa" }, "comes in on “" + p.deixa + "” · point " + p.ponto) : h("span", { class: "deixa" }, "after the last sentence"))),
          )
        : h("p", { class: "apoio" }, "The numbers are the points of the outline: where the mouse is in each one.");
    return h(
      "section",
      { class: "bloco" },
      h("h2", {}, "Scene map"),
      h("figure", { class: "cena-fig" }, palco, h("figcaption", {}, c.onde)),
      c.figura === "mapa" && h("p", { class: "apoio" }, h("a", { href: K.mapas, target: "_blank", rel: "noopener" }, "Open the map (tldraw)"), ". ", K.mapa_teclas.map(([t, o], n) => [n ? " · " : "", h("kbd", {}, t), " " + o]), ". ", K.mapa_nota),
      c.figura === "mapa" && h("p", { class: "apoio" }, "The pieces come in in this order, one per ", h("kbd", {}, "→"), ":"),
      legenda,
      h("dl", { class: "prep" }, h("dt", {}, "Before recording"), h("dd", {}, c.antes), h("dt", {}, "Between passes"), h("dd", {}, c.entre)),
    );
  }

  function frase(f) {
    const fala = h("p", { class: "fala" });
    f.linhas.forEach((itens, n) => {
      if (n) fala.append(" ");
      fala.append(M.linha(itens));
    });
    const difere = f.difere.length > 0 && h("p", { class: "difere" }, "on the practice page: ", f.difere.map((d, n) => [n ? " · " : "", h("span", {}, "“" + d.treino + "” → “" + d.kit + "”")]));
    return h("div", { class: "frase" }, fala, difere);
  }

  function cabecaDoPonto(p, grande) {
    return h(
      "header",
      {},
      h("h3", {}, p.titulo),
      h("span", { class: "olhar", title: p.rosto_porque || "" }, grande ? "big face: look at the camera" : "the screen covers you: only the voice counts"),
    );
  }

  function textoDoPonto(p) {
    return h(
      "details",
      { class: "texto" },
      h("summary", {}, "Pass 1: the text ", h("span", {}, p.frases.length + (p.frases.length > 1 ? " sentences" : " sentence") + " · " + tempo(p.segundos))),
      p.frases.map(frase),
      !p.texto_do_kit && h("p", { class: "difere" }, h("a", { href: K.treino + "?f=" + p.frases[0].id + "&e=ponto", target: "_blank", rel: "noopener" }, "hear this point on the practice page ↗")),
    );
  }

  function ponto(c, p, n) {
    const grande = p.rosto === "grande";
    const direcao = [["Do", p.faz], ["Show", p.mostra], ["Point", p.aponta], ["Advance", p.avanca]].filter(([, v]) => v);
    return h(
      "article",
      { class: "ponto" + (grande ? " rosto" : "") },
      h("span", { class: "num" }, String(n)),
      h(
        "div",
        { class: "ponto-corpo" },
        cabecaDoPonto(p, grande),
        h(
          "div",
          { class: "ponto-grade" },
          h(
            "div",
            {},
            h("p", { class: "ideia" }, p.ideia),
            h("ul", { class: "ancoras", "aria-label": "Cues" }, p.ancoras.map((a) => h("li", {}, a))),
            p.nota && h("p", { class: "aviso" }, p.nota),
            p.reserva && h("p", { class: "reserva" }, h("span", {}, "Fallback: "), p.reserva),
            grande && p.rosto_porque && h("p", { class: "aviso" }, p.rosto_porque),
          ),
          h("dl", { class: "direcao" }, direcao.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])),
        ),
        textoDoPonto(p),
      ),
    );
  }

  function pauta(c) {
    const abrir = h("button", { type: "button", class: "elo-botao", onclick: () => {
      const todos = [...document.querySelectorAll("details.texto")];
      const fechar = todos.every((d) => d.open);
      todos.forEach((d) => (d.open = !fechar));
      abrir.textContent = fechar ? "open the texts" : "close the texts";
    } }, "open the texts");
    return h(
      "section",
      { class: "bloco pauta" },
      h("div", { class: "bloco-topo" }, h("h2", {}, "Outline"), abrir),
      h("p", { class: "apoio" }, "Per point: the idea, the cues and the direction. The model text is folded away; it is for pass 1."),
      c.pontos.map((p, n) => ponto(c, p, n + 1)),
    );
  }

  function pergunta(item, primeiro, titulo) {
    const p = item.pergunta;
    if (item.chave in notas) return [h("p", { class: "dada" }, h("span", {}, titulo), h("strong", {}, notas[item.chave]), h("button", { type: "button", class: "elo-botao", onclick: () => votar(item, null) }, "change"))];
    if (item !== primeiro) return [h("p", { class: "depois" }, titulo)];
    return [
      h("p", { class: "pergunta" }, titulo, h("small", {}, p.ajuda)),
      h("div", { class: "opcoes", role: "group", "aria-label": titulo }, p.opcoes.map((o) => h("button", { type: "button", "data-voto-opcao": o, onclick: () => votar(item, o) }, o))),
    ];
  }

  function voto(c) {
    const item = ITENS.find((i) => !i.fim && i.cena === c.cena);
    const caixa = h("div", { class: "voto" }, pergunta(item, item, item.pergunta.titulo));
    if (item.chave in notas) {
      const resto = pendentes(false)[0];
      if (resto) caixa.append(h("button", { type: "button", class: "botao", "data-voto-avancar": true, onclick: () => ir(resto.cena) }, "Scene " + resto.cena + " →"));
      else caixa.append(h("button", { type: "button", class: "botao", onclick: () => $("fim").scrollIntoView({ behavior: "smooth" }) }, pendentes().length ? "End of the session ↓" : "See the summary of the day ↓"));
    }
    return caixa;
  }

  function votar(item, valor) {
    if (valor == null) delete notas[item.chave];
    else notas[item.chave] = valor;
    guardarNotas();
    desenhar();
  }

  function aquecimento(c) {
    const vao = 248 / K.cenas.length;
    const cenas = K.cenas.map((x, n) => {
      const cx = 24 + vao * n;
      const atual = x.cena === c.cena ? " atual" : "";
      return `<g id="aq-cena-${x.cena}" class="aq-cena${atual}"><title>Scene ${x.cena}: the model audio and the hard terms on loop</title><circle cx="${cx}" cy="26" r="10.5"/><text x="${cx}" y="29.6" text-anchor="middle">${x.cena}</text><path class="aq-laco" d="M${cx + 16} 26a5 5 0 1 0 5-5m-2.6-2.6 2.6 2.6-2.6 2.6"/></g>`;
    });
    const figura = h("figure", { class: "aq" });
    figura.innerHTML = `<svg viewBox="0 0 340 58" role="img" aria-label="One single block of about 10 minutes with today's scenes and the terms on loop, and then OBS"><g id="aq-bloco"><title>One warm-up only, about 10 minutes in total</title><rect class="aq-bloco" x="1" y="8" width="262" height="36" rx="18"/></g>${cenas.join("")}<g id="aq-obs"><title>After the warm-up, OBS</title><path class="aq-seta" d="M268 26h20m-5-4.5 5 4.5-5 4.5"/><rect class="aq-obs" x="294" y="13" width="45" height="26" rx="6"/><text class="aq-obs-nome" x="316.5" y="29.6" text-anchor="middle">OBS</text></g><text class="aq-eixo" x="3" y="56">0</text><text class="aq-eixo" x="262" y="56" text-anchor="end">~10 min in total</text></svg>`;
    return figura;
  }

  function passos(c) {
    const termosDaCena = c.termos.map((t) => t.palavra).join(" · ");
    return h(
      "div",
      { class: "roteiro" },
      h(
        "ol",
        { class: "passos" },
        h(
          "li",
          {},
          h("span", { class: "passo-n" }, "1"),
          h("h2", {}, "Shadow before recording"),
          h("p", { class: "quando" }, "~10 min in total · on the recording day"),
          h("p", {}, "One warm-up only, before you start OBS: listen and repeat along with the model audio of the scenes you record today, with the hard terms on loop inside those 10 minutes. Without recording your voice."),
          aquecimento(c),
          h("p", { class: "miudo" }, "It is not 2 min per scene and not a separate daily session. Already warmed up today? Go to step 2."),
          termosDaCena && h("p", { class: "miudo" }, "In this scene, on loop: ", h("b", {}, termosDaCena), " ", h("button", { type: "button", class: "elo-botao", onclick: () => $("termos").scrollIntoView({ behavior: "smooth" }) }, "hear ↓")),
          h("a", { class: "botao", href: K.treino + "?f=" + c.primeira + "&e=ponto", target: "_blank", rel: "noopener" }, "Open the practice page at scene " + c.cena + " ↗"),
        ),
        h(
          "li",
          {},
          h("span", { class: "passo-n" }, "2"),
          h("h2", {}, "OBS: three passes, one file"),
          h("ul", { class: "passadas" }, h("li", {}, h("b", {}, "1st"), " reading the floating strip under the camera"), h("li", {}, h("b", {}, "2nd"), " with the cues only"), h("li", {}, h("b", {}, "3rd"), " free, as you would tell a friend")),
          h("div", { class: "aviso" }, h("b", {}, "1-minute warm-up, right before REC:"), h("ol", {}, h("li", {}, "Breathe in through the nose, out slowly through the mouth, twice as long. Three times."), h("li", {}, "Say the first sentence of the scene out loud once, a bit lower and slower than feels natural."), h("li", {}, "Record a throwaway take of the first point. It does not count: nerves go there. Then start the real passes."))),
          h("p", {}, "Start OBS once and record the three in a row. No rating between them. Slipped? Keep going. Restart the pass only if you lost the thread."),
          h("p", { class: "aviso" }, h("b", {}, "Strip test:"), " before scene 1, record 10 s and check that the strip does not show and that your eyes stay on the camera. The chief runs the test in OBS with you."),
          h("a", { class: "botao", href: FAIXA + c.cena, target: "_blank", rel: "noopener" }, "Open the strip at scene " + c.cena + " ↗"),
        ),
        h("li", {}, h("span", { class: "passo-n" }, "3"), h("h2", {}, "Effort, in 5 seconds"), h("p", {}, "Stop OBS and rate only the effort of this scene. The articulation score is not per scene: it is one only, at the end of the session."), voto(c)),
      ),
      h("p", { class: "passos-pe" }, "You can switch passes in the middle of a scene, between two pauses, if it feels natural."),
    );
  }

  function tela(c) {
    return [
      h("p", { class: "sobre" }, "Scene " + c.cena + " · " + c.pontos.length + " points · " + c.palavras + " words · " + tempo(c.segundos) + " in the model"),
      h("h1", {}, c.titulo),
      h("p", { class: "lide" }, c.tela),
      passos(c),
      h("div", { class: "colunas" }, pauta(c), h("div", { class: "lado" }, figura(c), termos(c))),
    ];
  }

  function fim() {
    const feitas = ITENS.length - pendentes().length;
    const pronto = feitas === ITENS.length;
    const sessao = ITENS.filter((i) => i.fim);
    const aberta = sessao.length > 0 && pendentes(false).length === 0;
    $("progresso").textContent = pronto ? "" : "Ratings of the day: " + feitas + " of " + ITENS.length + ". The summary shows after the last one.";
    $("sessao").hidden = !aberta;
    $("sessao-voto").replaceChildren(...(aberta ? sessao.flatMap((i) => pergunta(i, pendentes(true)[0], i.texto)) : []));
    $("resumo").hidden = !pronto;
    $("resumo-texto").value = pronto ? ["Block D · ratings of the day"].concat(ITENS.map((i) => i.texto + ": " + notas[i.chave]), DESEMPATE).join("\n") : "";
  }

  function desenhar() {
    parar();
    const montagem = aba === "montagem";
    $("montagem").hidden = !montagem;
    $("cena").hidden = montagem;
    for (const b of $("abas").children) b.setAttribute("aria-current", String(b.dataset.aba === String(aba)));
    if (!montagem) $("cena").replaceChildren(...tela(K.cenas.find((c) => c.cena === aba)));
    fim();
  }

  function ir(destino) {
    aba = destino;
    history.replaceState(null, "", "#" + (destino === "montagem" ? "montagem" : "cena=" + destino));
    desenhar();
    window.scrollTo(0, 0);
  }

  function inicio() {
    document.body.setAttribute("data-voto-itens", JSON.stringify(ITENS.map((i) => i.texto)));
    const abas = [{ id: "montagem", nome: "Setup", sub: "once" }].concat(K.cenas.map((c) => ({ id: c.cena, nome: "Scene " + c.cena, sub: c.titulo })));
    $("abas").append(...abas.map((a) => h("button", { type: "button", "data-aba": a.id, onclick: () => ir(a.id) }, h("b", {}, a.nome), h("span", {}, a.sub))));
    $("focos").append(...K.focos.map((f) => h("li", {}, h("b", {}, f.nome), h("span", {}, f.como))));
    $("legenda").append(...K.classes.map((c) => h("div", { class: "classe" }, h("span", { class: "classe-n" }, String(c.n)), h("div", {}, h("b", {}, c.nome), h("p", {}, c.como)), h("p", { class: "fala" }, M.linha(c.exemplo)))));
    $("copiar").addEventListener("click", () => {
      const campo = $("resumo-texto");
      campo.select();
      const feito = () => ($("copiado").textContent = "copied");
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(campo.value).then(feito, () => document.execCommand("copy") && feito());
      else if (document.execCommand("copy")) feito();
    });
    $("zerar").addEventListener("click", () => {
      if (!window.confirm("Clear the ratings in this browser?")) return;
      notas = {};
      guardarNotas();
      ir(K.cenas[0].cena);
    });
    $("abrir-faixa").href = FAIXA + K.cenas[0].cena;
    const pedido = location.hash.match(/^#(montagem|cena=(\d+))$/);
    const cena = pedido && pedido[2] && K.cenas.find((c) => c.cena === Number(pedido[2]));
    const falta = pendentes(false)[0];
    aba = pedido && pedido[1] === "montagem" ? "montagem" : cena ? cena.cena : falta ? falta.cena : K.cenas[K.cenas.length - 1].cena;
    desenhar();
  }

  inicio();
})();

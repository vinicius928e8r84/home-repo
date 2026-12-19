(function () {
  const window = globalThis;
  const { document, location, history } = window;
  const T = window.TREINO;
  const M = window.Marcas;
  const Som = window.Som;
  const G = window.Gravar;
  const CHAVE = "treino-v3";
  const PROSODIA = new Set([4, 5, 7, 8, 9, 10, 11]);
  const LACOS = ["nao", "junto", "eco"];
  const PASSOS = [
    { id: "grupos", nome: "Word groups", como: "three words at a time", um: "Word group" },
    { id: "frase", nome: "Sentence", como: "one at a time", um: "Sentence" },
    { id: "ponto", nome: "Paragraph", como: "one point of the outline", um: "Paragraph" },
    { id: "cena", nome: "Whole scene", como: "start to end, then record it", um: "Whole scene" },
    { id: "livre", nome: "Say it freely", como: "no text: cover the list", um: "" },
  ];
  const $ = (id) => document.getElementById(id);
  const no = (tag, classe, texto) => M.no(document, tag, classe, texto);
  const palavras = new Map();
  const guardado = ler();
  const e = {
    cena: 0,
    passo: "frase",
    u: 0,
    vel: guardado.vel === 0.8 ? 0.8 : 1,
    laco: LACOS.includes(guardado.laco) ? guardado.laco : "junto",
    prosodia: guardado.prosodia === true,
    livre: "falar",
    tocado: 0,
    aviso: "",
  };

  function ler() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE)) || {};
    } catch (erro) {
      return {};
    }
  }

  function guardar() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify({ vel: e.vel, laco: e.laco, prosodia: e.prosodia }));
    } catch (erro) {
      e.aviso = "This browser did not keep your settings.";
    }
  }

  function botao(texto, ao, classe) {
    const b = no("button", classe || "", texto);
    b.type = "button";
    b.addEventListener("click", ao);
    return b;
  }

  const cena = () => T.cenas[e.cena];
  const chave = () => cena().cena + ":" + e.passo + ":" + e.u;
  const frases = (c) => c.pontos.flatMap((p) => p.frases);
  const inteira = (f) => ({ f, de: 0, ate: f.fatias.length });

  function unidades(c, passo) {
    if (passo === "grupos") return frases(c).flatMap((f) => f.grupos.map(([de, ate]) => [{ f, de, ate }]));
    if (passo === "frase") return frases(c).map((f) => [inteira(f)]);
    if (passo === "ponto") return c.pontos.map((p) => p.frases.map(inteira));
    if (passo === "cena") return [frases(c).map(inteira)];
    return [];
  }

  function trechos(unidade) {
    const k = 1 / e.vel;
    return unidade.map(({ f, de, ate }) => {
      const marcas = [];
      for (let i = de; i < ate; i += 1) marcas.push({ de: f.fatias[i][0] * k, ate: f.fatias[i][1] * k, chave: f.id + ":" + i });
      return { url: e.vel === 1 ? f.audio : f.lenta, de: f.fatias[de][0] * k, ate: f.fatias[ate - 1][1] * k, folga: f.pausa, marcas };
    });
  }

  function segundos(unidade) {
    const partes = trechos(unidade);
    return partes.reduce((s, t, n) => s + t.ate - t.de + (n + 1 < partes.length ? t.folga : 0), 0);
  }

  function passar(chave) {
    for (const w of document.querySelectorAll(".p.agora")) w.classList.remove("agora");
    const w = chave && palavras.get(chave);
    if (w) w.classList.add("agora");
    if (w) legendar(w.closest(".frase").dataset.f, Number(w.dataset.i));
  }

  function legendar(fid, i) {
    const f = frases(cena()).find((x) => x.id === fid);
    if (f) window.Legenda.mostrar(f, f.itens.filter((x) => "t" in x).map((x) => x.t), i);
  }

  function soar(unidade, laco) {
    e.aviso = "";
    Som.tocar(trechos(unidade), laco === "nao" ? null : laco, {
      passar,
      parar: barra,
      tempo: (dt) => {
        e.tocado += dt;
        relogio();
      },
      erro: (texto) => {
        e.aviso = texto;
        barra();
      },
    });
    barra();
  }

  function tocar() {
    const us = unidades(cena(), e.passo);
    if (us.length) soar(us[e.u], e.laco);
  }

  function gravar() {
    const u = unidades(cena(), e.passo)[e.u];
    if (!u) return;
    Som.parar();
    e.aviso = "";
    const partes = u.map((t) => t.f.id + ":" + t.de + "-" + t.ate).join(",");
    G.alternar({ chave: chave(), partes, passo: e.passo, nome: PASSOS.find((p) => p.id === e.passo).nome });
  }

  function alternar() {
    if (Som.tocando()) Som.parar();
    else tocar();
  }

  function andar(passos) {
    const us = unidades(cena(), e.passo);
    const novo = Math.min(us.length - 1, Math.max(0, e.u + passos));
    if (novo === e.u || !us.length) return;
    const tocando = Som.tocando();
    e.u = novo;
    pintar(true);
    if (tocando) tocar();
  }

  function irPara(fid, i) {
    const us = unidades(cena(), e.passo);
    const achado = us.findIndex((u) => u.some((t) => t.f.id === fid && i >= t.de && i < t.ate));
    if (achado < 0) return;
    e.u = achado;
    pintar(false);
    tocar();
  }

  function trocarCena(n) {
    Som.parar();
    Object.assign(e, { cena: n, u: 0, livre: "falar" });
    tudo();
    window.scrollTo(0, 0);
  }

  function trocarPasso(id) {
    if (id === e.passo) return;
    const antes = unidades(cena(), e.passo)[e.u];
    Som.parar();
    const veio = e.passo === "livre" || id === "livre";
    e.passo = id;
    e.livre = "falar";
    const us = unidades(cena(), id);
    const alvo = antes ? us.findIndex((u) => u.some((t) => t.f === antes[0].f && antes[0].de >= t.de && antes[0].de < t.ate)) : 0;
    e.u = Math.max(0, alvo);
    if (veio) palco();
    escada();
    pintar(true);
  }

  function ajustar(campo, valor) {
    const tocando = Som.tocando();
    e[campo] = valor;
    guardar();
    barra();
    document.body.classList.toggle("prosodia", e.prosodia);
    if (campo === "vel") {
      aquecer();
      if (tocando) tocar();
    }
    if (campo === "laco") Som.repetir(valor === "nao" ? null : valor);
  }

  function aquecer() {
    for (const f of frases(cena())) Som.carregar(e.vel === 1 ? f.audio : f.lenta).catch(() => {});
  }

  function abas() {
    const nav = $("abas");
    nav.replaceChildren();
    T.cenas.forEach((c, n) => {
      const b = botao("", () => trocarCena(n));
      b.append(no("b", "", "Scene " + c.cena), no("span", "", c.titulo));
      b.setAttribute("aria-current", String(n === e.cena));
      nav.append(b);
    });
  }

  function escada() {
    const ol = $("escada");
    ol.replaceChildren();
    PASSOS.forEach((p, n) => {
      const b = botao("", () => trocarPasso(p.id));
      b.append(no("i", "", String(n + 1)), no("b", "", p.nome), no("span", "", p.como));
      b.setAttribute("aria-current", p.id === e.passo ? "step" : "false");
      b.title = p.nome + " (key " + (n + 1) + ")";
      ol.appendChild(no("li")).append(b);
    });
  }

  function frase(f, c) {
    const span = M.linha(f.itens);
    span.classList.add("frase");
    span.dataset.f = f.id;
    span.querySelectorAll(".p").forEach((w, i) => {
      w.dataset.i = i;
      palavras.set(f.id + ":" + i, w);
      if (f.erros[i] === undefined) return;
      w.classList.add("erro");
      w.dataset.diz = c.erros[f.erros[i]].respell;
    });
    for (const i of f.soltos) {
      const elo = palavras.get(f.id + ":" + (i + 1)).previousElementSibling;
      if (!elo || !elo.classList.contains("elo")) continue;
      elo.classList.add("solto");
      elo.title = "The model voice breaks this link. Link it yourself.";
    }
    return span;
  }

  function livre(caixa, c) {
    const bloco = caixa.appendChild(no("article", "livre"));
    bloco.append(
      no("p", "sobre", "Rehearsal of pass 3 · no text, no audio"),
      no("h2", "", "Say it freely"),
      no("p", "lide", "Say scene " + c.cena + " from start to end, as you would tell a friend. You are done when you covered every line below. It is the same list the strip shows in pass 3."),
    );
    if (e.livre === "falar") {
      bloco.append(window.Cobrir.ver(document, c.cobrir));
      bloco.append(botao("I said it: tick what I covered", () => {
        e.livre = "marcar";
        palco();
      }, "botao"));
      return;
    }
    bloco.append(window.Cobrir.marcar(document, c.cobrir));
    const fim = bloco.appendChild(no("p", "depois"));
    const elo = fim.appendChild(no("a", "botao", "Open the strip at scene " + c.cena + " ↗"));
    elo.href = T.faixa + "?cena=" + c.cena;
    elo.target = "_blank";
    elo.rel = "noopener";
    fim.append(botao("Start again (R)", recomecar, "elo-botao"));
  }

  function recomecar() {
    if (e.passo !== "livre") return;
    e.livre = "falar";
    palco();
  }

  function palco() {
    const c = cena();
    const caixa = $("palco");
    palavras.clear();
    caixa.replaceChildren();
    if (e.passo === "livre") return livre(caixa, c);
    c.pontos.forEach((p, n) => {
      const bloco = caixa.appendChild(no("article", "ponto"));
      const cab = bloco.appendChild(no("header"));
      cab.append(no("span", "num", String(n + 1)), no("h2", "", p.titulo), no("p", "ideia", p.ideia));
      const texto = bloco.appendChild(no("p", "texto"));
      for (const f of p.frases) texto.append(frase(f, c), " ");
    });
  }

  function pintar(rolar) {
    const us = unidades(cena(), e.passo);
    const primeiro = marcarAlvos(us[e.u] || []);
    const t0 = (us[e.u] || [])[0];
    if (t0) legendar(t0.f.id, t0.de);
    G.pintar(palavras, $("take"), chave());
    barra();
    endereco();
    if (rolar && primeiro) rolarAte(primeiro);
  }

  function marcarAlvos(unidade) {
    const alvos = new Set();
    for (const t of unidade) for (let i = t.de; i < t.ate; i += 1) alvos.add(t.f.id + ":" + i);
    let primeiro = null;
    for (const [chave, w] of palavras) {
      w.classList.toggle("alvo", alvos.has(chave));
      primeiro = primeiro || (alvos.has(chave) ? w : null);
    }
    return primeiro;
  }

  function rolarAte(primeiro) {
    const r = primeiro.getBoundingClientRect();
    const teto = window.innerHeight - $("barra").offsetHeight - 60;
    if (r.top < 70 || r.bottom > teto) window.scrollTo({ top: window.scrollY + r.top - window.innerHeight * 0.3, behavior: "smooth" });
  }

  function textoDoPasso(passo, us, semSom) {
    if (semSom) return "Say it freely: no audio in this step";
    const conta = us.length > 1 ? " " + (e.u + 1) + " of " + us.length : "";
    return passo.um + conta + " · " + segundos(us[e.u]).toFixed(1) + " s";
  }

  function barra() {
    const us = unidades(cena(), e.passo);
    const passo = PASSOS.find((p) => p.id === e.passo);
    const semSom = e.passo === "livre";
    $("tocar").textContent = Som.tocando() ? "■ Stop" : "▶ Play";
    $("tocar").disabled = semSom;
    $("antes").disabled = semSom || e.u === 0;
    $("depois").disabled = semSom || e.u >= us.length - 1;
    gravarBotao(semSom);
    $("onde").textContent = e.aviso || G.texto() || textoDoPasso(passo, us, semSom);
    $("onde").classList.toggle("erro", e.aviso !== "" || G.falhou());
    $("curvas").href = T.curvas + "?f=" + encodeURIComponent(semSom ? frases(cena())[0].id : us[e.u][0].f.id);
    botoes();
  }

  function gravarBotao(semSom) {
    $("gravar").textContent = G.fase() === "gravando" ? "■ Stop" : "● Record";
    $("gravar").disabled = semSom || G.fase() === "ouvindo";
    $("gravar").classList.toggle("gravando", G.fase() === "gravando");
  }

  function botoes() {
    for (const b of document.querySelectorAll("[data-laco]")) b.setAttribute("aria-pressed", String(b.dataset.laco === e.laco));
    for (const b of document.querySelectorAll("[data-vel]")) b.setAttribute("aria-pressed", String(Number(b.dataset.vel) === e.vel));
    $("prosodia").setAttribute("aria-pressed", String(e.prosodia));
  }

  function relogio() {
    const s = Math.floor(e.tocado);
    $("relogio").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }

  function endereco() {
    const u = new URL(location.href);
    u.search = "";
    u.searchParams.set("cena", cena().cena);
    u.searchParams.set("passo", e.passo);
    if (e.u) u.searchParams.set("u", e.u + 1);
    history.replaceState(null, "", u);
  }

  function onde(c, n) {
    for (const f of frases(c)) {
      const i = Object.keys(f.erros).find((chave) => f.erros[chave] === n);
      if (i !== undefined) return { f, i: Number(i) };
    }
    return null;
  }

  function erros() {
    const c = cena();
    const caixa = $("erros");
    const lide = c.erros.length
      ? "The ones the practice log shows you get wrong in this scene. They are highlighted in the text, with how to say them."
      : "No word of this scene shows wrong in the practice log.";
    caixa.replaceChildren(no("h2", "", "Words to watch"), no("p", "apoio", lide));
    c.erros.forEach((er, n) => {
      const lugar = onde(c, n);
      const item = caixa.appendChild(no("div", "erro-item"));
      const cab = item.appendChild(no("p", "erro-cab"));
      cab.append(no("b", "", er.palavra), no("span", "diz", er.respell));
      item.append(no("p", "dica", er.tip), no("p", "prova", er.prova));
      const so = [{ f: lugar.f, de: lugar.i, ate: lugar.i + 1 }];
      const botoes = item.appendChild(no("p", "erro-botoes"));
      botoes.append(
        botao("▶ word", () => soar(so, "nao")),
        botao("↻ on loop", () => soar(so, "eco")),
        botao("▶ in the sentence", () => soar([inteira(lugar.f)], "nao")),
      );
    });
  }

  function voz() {
    const m = T.medida;
    const caixa = $("voz");
    const porId = new Map(T.cenas.flatMap((c) => frases(c).map((f) => [f.id, { f, c }])));
    caixa.replaceChildren(
      no("h2", "", "The model voice"),
      no("p", "apoio", "One voice at natural speed. 0.8 is the same audio stretched, so the links stay linked."),
      no("p", "medida", m.ligados + " of " + m.elos + " marked links come out linked in the audio (less than " + Math.round(m.limiar_s * 1000) + " ms between the two words)."),
    );
    if (!m.soltos.length) return;
    caixa.append(no("p", "apoio", "The voice breaks these. They have a dashed arc in the text: link them yourself."));
    const lista = caixa.appendChild(no("p", "erro-botoes"));
    for (const s of m.soltos) {
      const { f, c } = porId.get(s.frase);
      const grupo = f.grupos.find(([de, ate]) => s.i >= de && s.i < ate);
      const de = Math.min(grupo[0], s.i);
      const ate = Math.max(grupo[1], s.i + 2);
      lista.append(botao("▶ " + s.par + " · scene " + c.cena + " · " + Math.round(s.vao_s * 1000) + " ms", () => soar([{ f, de, ate }], "nao")));
    }
  }

  function legenda() {
    const dl = $("legenda");
    dl.replaceChildren();
    for (const classe of T.classes) {
      const extra = PROSODIA.has(classe.n);
      const linha = dl.appendChild(no("div", extra ? "extra" : ""));
      const dt = linha.appendChild(no("dt", "texto" + (extra ? " prosodia" : "")));
      dt.append(M.linha(classe.exemplo));
      const dd = linha.appendChild(no("dd"));
      dd.append(no("b", "", classe.nome), " " + classe.como);
      if (extra) dd.append(no("span", "selo-extra", "marks+"));
    }
    const solto = dl.appendChild(no("div"));
    const dt = solto.appendChild(no("dt", "texto"));
    dt.append(M.linha([{ t: "delete", p: [["", "delete"]] }, { t: "or", p: [["", "or"]], elo: "" }]));
    dt.querySelector(".elo").classList.add("solto");
    solto.appendChild(no("dd")).append(no("b", "", "Dashed arc"), " The model voice does not link here. You do.");
  }

  function tudo() {
    const c = cena();
    document.body.classList.toggle("prosodia", e.prosodia);
    $("bloco").textContent = "Block " + T.bloco;
    $("sobre").textContent = "Scene " + c.cena + " · " + c.pontos.length + " points · " + c.palavras + " words · " + Math.round(c.segundos) + " s in the model";
    $("titulo").textContent = c.titulo;
    window.Legenda.montar($("faixa-frase"));
    abas();
    escada();
    palco();
    erros();
    pintar(false);
    aquecer();
  }

  function doEndereco() {
    const q = new URLSearchParams(location.search);
    const fid = q.get("f");
    const n = T.cenas.findIndex((c) => String(c.cena) === q.get("cena") || (fid && frases(c).some((f) => f.id === fid)));
    if (n >= 0) e.cena = n;
    const passo = q.get("passo") || (q.get("e") === "ponto" ? "ponto" : "");
    if (PASSOS.some((p) => p.id === passo)) e.passo = passo;
    unidadeDoEndereco(q, fid);
  }

  function unidadeDoEndereco(q, fid) {
    const us = unidades(cena(), e.passo);
    const u = fid ? us.findIndex((x) => x.some((t) => t.f.id === fid)) : Number(q.get("u") || 1) - 1;
    if (u >= 0 && u < us.length) e.u = u;
  }

  const ATALHOS = {
    " ": () => alternar(),
    arrowleft: () => andar(-1),
    arrowright: () => andar(1),
    l: () => ajustar("laco", LACOS[(LACOS.indexOf(e.laco) + 1) % LACOS.length]),
    s: () => ajustar("vel", e.vel === 1 ? 0.8 : 1),
    m: () => ajustar("prosodia", !e.prosodia),
    r: () => (e.passo === "livre" ? recomecar() : gravar()),
  };

  function teclas(ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.closest("a, input, textarea")) return;
    const tecla = ev.key.toLowerCase();
    const passo = PASSOS[Number(tecla) - 1];
    const acao = ATALHOS[tecla] || (passo && (() => trocarPasso(passo.id)));
    if (!acao) return;
    acao();
    ev.preventDefault();
  }

  function ligar() {
    $("tocar").addEventListener("click", alternar);
    $("gravar").addEventListener("click", gravar);
    G.ouvir((novo) => {
      if (!novo) return barra();
      pintar(false);
      if (!$("take").hidden) $("take").scrollIntoView({ block: "center", behavior: "smooth" });
    });
    $("antes").addEventListener("click", () => andar(-1));
    $("depois").addEventListener("click", () => andar(1));
    $("prosodia").addEventListener("click", () => ajustar("prosodia", !e.prosodia));
    for (const b of document.querySelectorAll("[data-laco]")) b.addEventListener("click", () => ajustar("laco", b.dataset.laco));
    for (const b of document.querySelectorAll("[data-vel]")) b.addEventListener("click", () => ajustar("vel", Number(b.dataset.vel)));
    $("palco").addEventListener("click", (ev) => {
      const w = ev.target.closest(".p[data-i]");
      if (w) irPara(w.closest(".frase").dataset.f, Number(w.dataset.i));
    });
    document.addEventListener("keydown", teclas);
  }

  doEndereco();
  ligar();
  legenda();
  voz();
  tudo();
})();

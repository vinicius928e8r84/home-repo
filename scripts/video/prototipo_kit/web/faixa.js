(function () {
  const window = globalThis;
  const { document, history, location, screen } = window;
  const K = window.KIT;
  const M = window.Marcas;
  const C = window.Cobrir;
  const CHAVE = "kit-bloco-d-faixa";
  const CONTAGEM_S = 5;
  const PPM = { min: 90, max: 230, passo: 5 };
  const LETRA = { min: 14, max: 44, passo: 2, padrao: 24 };
  const JANELA = { larg: 720, alt: 200, min_larg: 320, min_alt: 120 };
  const NOMES = { 1: "1 text", 2: "2 cues", 3: "3 free" };
  const raiz = document.getElementById("faixa");
  const $ = (id) => raiz.querySelector("#" + id);
  const fora = (id) => document.getElementById(id);
  const pedido = new URLSearchParams(location.search);
  const guardado = ler();
  const e = {
    cena: Math.max(0, K.cenas.findIndex((c) => String(c.cena) === pedido.get("cena"))),
    passada: [1, 2, 3].includes(Number(pedido.get("passada"))) ? Number(pedido.get("passada")) : 1,
    i: 0,
    auto: guardado.auto !== false,
    ppm: Number(guardado.ppm) || K.ritmo_ppm,
    letra: limitar(Number(guardado.letra) || LETRA.padrao, LETRA.min, LETRA.max),
    escura: guardado.escura === true,
    prosodia: guardado.prosodia === true,
    larg: Math.max(JANELA.min_larg, Number(guardado.larg) || JANELA.larg),
    alt: Math.max(JANELA.min_alt, Number(guardado.alt) || JANELA.alt),
    rodando: false,
    contando: 0,
    prazo: 0,
    resta: 0,
    inicio: 0,
    passos: [],
  };
  let alvo = window;
  let relogio = null;
  let roda = 0;

  function limitar(v, min, max) {
    return Math.max(min, Math.min(max, v));
  }

  function ler() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE)) || {};
    } catch (erro) {
      return {};
    }
  }

  function guardar() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify({ auto: e.auto, ppm: e.ppm, letra: e.letra, escura: e.escura, prosodia: e.prosodia, larg: e.larg, alt: e.alt }));
    } catch (erro) {
      return;
    }
  }

  function no(tag, classe, texto) {
    return M.no(document, tag, classe, texto);
  }

  function cena() {
    return K.cenas[e.cena];
  }

  function fator() {
    return cena().ppm_modelo / e.ppm;
  }

  function comecaLigada(itens) {
    return itens.length > 0 && "elo" in itens[0];
  }

  function aviso(titulo, texto, proxima) {
    const d = no("div", "ponto aviso");
    d.append(no("b", "", titulo));
    if (texto) d.append(" ", texto);
    return { no: d, frase: d, ponto: d, s: 0, fim: true, proxima };
  }

  function pontoDaPassada(p, n) {
    const d = no("div", "ponto");
    d.lang = "en";
    d.append(p.rosto === "grande" ? no("span", "num rosto", n + " · look at the camera") : no("span", "num", String(n)));
    const passos = [];
    if (e.passada === 2) {
      p.ancoras.forEach((a, k) => {
        if (k) d.append(no("span", "sep", " · "));
        const f = d.appendChild(no("span", "frase ancora", a));
        passos.push({ no: f, frase: f, ponto: d, n, rosto: p.rosto, s: p.segundos / p.ancoras.length });
      });
      return passos;
    }
    p.frases.forEach((frase, k) => {
      if (k) d.append(" ");
      let f = d.appendChild(no("span", "frase"));
      frase.linhas.forEach((itens, j) => {
        if (frase.cortes.includes(j)) {
          d.append(" ");
          f = d.appendChild(no("span", "frase"));
        } else if (j && !comecaLigada(itens)) f.append(" ");
        const l = f.appendChild(M.linha(itens));
        passos.push({ no: l, frase: f, ponto: d, n, rosto: p.rosto, s: frase.segundos[j] });
      });
    });
    return passos;
  }

  function montar() {
    const c = cena();
    let passos = [];
    if (e.passada === 3) {
      passos.push(aviso("Free.", "Tell it like you would tell a friend. Click when you finish. Cover these:", null));
      passos.push(aviso("End of scene " + c.cena + ".", "Tick what you covered.", null));
      passos[0].no.append(C.ver(document, c.cobrir));
      passos[1].no.append(C.marcar(document, c.cobrir), no("p", "", "Then stop OBS and mark your effort for this scene in the kit, 1 to 5."));
      passos.forEach((p) => p.no.classList.add("so"));
    } else {
      c.pontos.forEach((p, n) => {
        passos = passos.concat(pontoDaPassada(p, n + 1));
      });
      passos.push(aviso("End of pass " + e.passada + ".", c.entre + " Then click for pass " + (e.passada + 1) + ".", e.passada + 1));
    }
    e.passos = passos;
    $("rolo").replaceChildren(...new Set(passos.map((p) => p.ponto)));
  }

  function retangulos(el, base) {
    const linhas = [];
    for (const r of el.getClientRects()) {
      if (r.width <= 0) continue;
      const c = { x: r.left - base.left, y: r.top - base.top, w: r.width, h: r.height };
      const igual = linhas.find((l) => Math.abs(l.y + l.h / 2 - c.y - c.h / 2) < l.h / 2);
      if (!igual) linhas.push(c);
      else {
        const direita = Math.max(igual.x + igual.w, c.x + c.w);
        const baixo = Math.max(igual.y + igual.h, c.y + c.h);
        igual.x = Math.min(igual.x, c.x);
        igual.y = Math.min(igual.y, c.y);
        igual.w = direita - igual.x;
        igual.h = baixo - igual.y;
      }
    }
    return linhas.sort((a, b) => a.y - b.y);
  }

  function proximaFrase() {
    const atual = e.passos[e.i];
    return e.passos.slice(e.i + 1).find((p) => p.frase !== atual.frase) || atual;
  }

  function desenharMarcas(rolo, grupo, fim) {
    if (fim) return;
    for (const r of grupo) {
      const m = no("span", "marca");
      m.style.cssText = "left:" + (r.x - 3) + "px;top:" + (r.y - 1) + "px;width:" + (r.w + 6) + "px;height:" + (r.h + 2) + "px";
      rolo.append(m);
    }
  }

  function posicionar() {
    const rolo = $("rolo");
    const atual = e.passos[e.i];
    for (const m of rolo.querySelectorAll(".marca")) m.remove();
    const base = rolo.getBoundingClientRect();
    const grupo = retangulos(atual.no, base);
    if (!grupo.length) return;
    const linha = parseFloat(alvo.getComputedStyle(rolo).lineHeight) || grupo[0].h;
    const folga = atual.fim ? 0 : Math.max(0, (linha - grupo[0].h) / 2);
    desenharMarcas(rolo, grupo, atual.fim);
    const altura = $("janela").clientHeight;
    const depois = retangulos(proximaFrase().no, base);
    const fundo = Math.max(grupo[grupo.length - 1].y + grupo[grupo.length - 1].h, depois.length ? depois[0].y + depois[0].h : 0) + folga;
    const frase = retangulos(atual.frase, base);
    const tetos = [atual.ponto.offsetTop - 5, frase[0].y - folga, grupo[0].y - folga];
    const teto = tetos.find((t) => fundo - t <= altura);
    rolo.style.transform = "translateY(" + -Math.max(0, Math.round(teto === undefined ? tetos[2] : teto)) + "px)";
  }

  function rotuloLivre() {
    if (e.passada !== 3) return "";
    if (e.rodando) return "finish";
    return e.i ? "tick ↑" : "";
  }

  function rotuloComecar(atual) {
    const livre = rotuloLivre();
    if (livre) return livre;
    if (atual.fim && atual.proxima) return "pass " + atual.proxima + " →";
    if (e.rodando || e.contando) return "pause";
    return e.i ? "go on" : "start";
  }

  function pintar(atual) {
    const c = cena();
    raiz.style.setProperty("--f", e.letra + "px");
    raiz.classList.toggle("escura", e.escura);
    raiz.classList.toggle("prosodia", e.prosodia);
    raiz.classList.toggle("livre", e.passada === 3);
    $("onde").textContent = "Scene " + c.cena + (atual.n ? " · " + atual.n + "/" + c.pontos.length : "");
    for (const b of $("passadas").children) b.setAttribute("aria-pressed", String(Number(b.dataset.passada) === e.passada));
    e.passos.forEach((p, n) => {
      p.frase.classList.toggle("agora", p.frase === atual.frase);
      p.frase.classList.toggle("passou", n < e.i && p.frase !== atual.frase);
    });
  }

  function mostrar() {
    const atual = e.passos[e.i];
    pintar(atual);
    posicionar();
    $("modo").textContent = e.auto ? "auto" : "by space";
    $("fundo").textContent = e.escura ? "light" : "dark";
    $("prosodia").setAttribute("aria-pressed", String(e.prosodia));
    $("ppm").textContent = e.ppm + " wpm";
    $("comecar").textContent = rotuloComecar(atual);
    $("comecar").classList.toggle("forte", !e.rodando && !e.contando);
    $("contagem").hidden = !e.contando;
    estado(alvo.performance.now());
  }

  function estado(agora) {
    const s = e.inicio ? Math.floor((agora - e.inicio) / 1000) : 0;
    $("estado").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }

  function prazoDe(agora) {
    e.prazo = agora + e.passos[e.i].s * fator() * 1000;
  }

  function parar() {
    if (e.rodando) e.resta = Math.max(0, e.prazo - alvo.performance.now());
    e.rodando = false;
    e.contando = 0;
  }

  function irPara(i, manual) {
    e.i = limitar(i, 0, e.passos.length - 1);
    const agora = alvo.performance.now();
    e.resta = 0;
    prazoDe(agora);
    if (e.passos[e.i].fim && e.passada !== 3) parar();
    if (manual && !e.inicio) e.inicio = agora;
    mostrar();
  }

  function irParaFrase(delta) {
    const atual = e.passos[e.i].frase;
    const comeco = e.passos.findIndex((p) => p.frase === atual);
    if (delta > 0) {
      const depois = e.passos.findIndex((p, n) => n > e.i && p.frase !== atual);
      return irPara(depois < 0 ? e.passos.length - 1 : depois, true);
    }
    if (e.i > comeco || comeco === 0) return irPara(comeco, true);
    const antes = e.passos[comeco - 1].frase;
    irPara(e.passos.findIndex((p) => p.frase === antes), true);
  }

  function comecar() {
    const agora = alvo.performance.now();
    if (!e.auto || e.passada === 3) {
      e.rodando = true;
      if (!e.inicio) e.inicio = agora;
      e.prazo = Infinity;
    } else if (e.resta) {
      e.rodando = true;
      e.prazo = agora + e.resta;
    } else {
      e.contando = agora + CONTAGEM_S * 1000;
    }
    mostrar();
  }

  function passada(n, seguir) {
    parar();
    e.passada = n;
    e.i = 0;
    e.resta = 0;
    e.inicio = 0;
    montar();
    mostrar();
    if (seguir) comecar();
  }

  function principalLivre() {
    if (e.rodando) {
      parar();
      irPara(1, true);
    } else if (!e.i) comecar();
  }

  function principalPasso() {
    if (e.contando || (e.rodando && e.auto)) {
      parar();
      mostrar();
    } else if (e.auto) comecar();
    else irPara(e.i + 1, true);
  }

  function principal() {
    const atual = e.passos[e.i];
    if (atual.fim && atual.proxima) passada(atual.proxima, true);
    else if (e.passada === 3) principalLivre();
    else principalPasso();
  }

  function endereco(janela) {
    return "faixa.html?cena=" + cena().cena + (janela ? "&janela=1" : "");
  }

  function trocarCena(delta) {
    e.cena = (e.cena + delta + K.cenas.length) % K.cenas.length;
    history.replaceState(null, "", endereco(document.body.classList.contains("janela-pequena")));
    fora("cena-de").textContent = "Opens at scene " + cena().cena + " · " + cena().titulo;
    passada(1, false);
  }

  function ajustar(chave, valor) {
    e[chave] = valor;
    guardar();
    mostrar();
  }

  function ritmo(delta) {
    ajustar("ppm", limitar(e.ppm + delta, PPM.min, PPM.max));
  }

  function letra(delta) {
    ajustar("letra", limitar(e.letra + delta, LETRA.min, LETRA.max));
  }

  function trocarModo() {
    parar();
    ajustar("auto", !e.auto);
  }

  function contar(agora) {
    const falta = Math.ceil((e.contando - agora) / 1000);
    if (falta <= 0) {
      e.contando = 0;
      e.rodando = true;
      e.inicio = e.inicio || agora;
      prazoDe(agora);
      mostrar();
      return;
    }
    const c = $("contagem");
    if (c.dataset.n === String(falta)) return;
    c.dataset.n = String(falta);
    c.replaceChildren(String(falta), no("small", "", "click the recorded window"));
  }

  function pulso() {
    const agora = alvo.performance.now();
    if (e.contando) contar(agora);
    else if (e.rodando && e.auto && e.passada !== 3 && agora >= e.prazo) irPara(e.i + 1, false);
    estado(agora);
  }

  const proximo = () => irPara(e.i + 1, true);
  const anterior = () => irPara(e.i - 1, true);
  const refazer = () => passada(e.passada, false);
  const TECLAS = {
    " ": principal,
    Enter: principal,
    ArrowRight: proximo,
    PageDown: proximo,
    ArrowLeft: anterior,
    PageUp: anterior,
    ArrowDown: () => irParaFrase(1),
    ArrowUp: () => irParaFrase(-1),
    a: trocarModo,
    A: trocarModo,
    "+": () => ritmo(PPM.passo),
    "=": () => ritmo(PPM.passo),
    "-": () => ritmo(-PPM.passo),
    _: () => ritmo(-PPM.passo),
    1: () => passada(1, false),
    2: () => passada(2, false),
    3: () => passada(3, false),
    r: refazer,
    R: refazer,
  };

  function emBotao(ev) {
    return Boolean(ev.target.closest && ev.target.closest("button, a"));
  }

  function tecla(ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const k = ev.key;
    if ((k === " " || k === "Enter") && emBotao(ev)) return;
    if (!Object.hasOwn(TECLAS, k)) return;
    TECLAS[k]();
    ev.preventDefault();
  }

  function rodinha(ev) {
    if (e.passada === 3) return;
    ev.preventDefault();
    const agora = Date.now();
    if (agora - roda < 140) return;
    roda = agora;
    irPara(e.i + (ev.deltaY > 0 ? 1 : -1), true);
  }

  function ouvir(janela) {
    janela.document.addEventListener("keydown", tecla);
    janela.addEventListener("resize", mostrar);
    if (relogio) relogio[0].clearInterval(relogio[1]);
    relogio = [janela, janela.setInterval(pulso, 80)];
    alvo = janela;
  }

  function copiar(texto, botao) {
    const feito = () => (botao.textContent = "Copied. Paste it in Chrome");
    const velho = () => {
      const campo = no("textarea", "", texto);
      document.body.append(campo);
      campo.select();
      if (document.execCommand("copy")) feito();
      campo.remove();
    };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(texto).then(feito, velho);
    else velho();
  }

  function erro(texto, elo) {
    const caixa = fora("erro");
    caixa.textContent = texto;
    if (elo) {
      const a = no("a", "", elo);
      const botao = no("button", "copiar", "Copy the link");
      a.href = elo;
      botao.type = "button";
      botao.addEventListener("click", () => copiar(elo, botao));
      caixa.append(" ", botao, " ", a);
    }
    caixa.hidden = !texto;
  }

  function semFlutuante() {
    if ("documentPictureInPicture" in window) return false;
    const ua = navigator.userAgent;
    const nome = /OPR\//.test(ua) ? "Opera GX" : /Firefox\//.test(ua) ? "Firefox" : "This browser";
    const elo = new URL(endereco(false), window.isSecureContext || !K.endereco ? location.href : K.endereco).href;
    if (window.isSecureContext || !K.endereco) erro(nome + " can't do this. Open this page in Chrome.", elo);
    else erro("The floating strip needs the https address. Open this link in Chrome.", elo);
    return true;
  }

  function aberta(sim) {
    document.body.classList.toggle("aberta", sim);
    fora("abrir").textContent = sim ? "Close the floating strip" : "Open the floating strip";
  }

  function lembrarTamanho(pip) {
    if (pip.innerWidth < JANELA.min_larg / 2 || pip.innerHeight < JANELA.min_alt / 2) return;
    e.larg = pip.innerWidth;
    e.alt = pip.innerHeight;
    guardar();
  }

  async function abrir() {
    if (alvo !== window) return alvo.close();
    if (semFlutuante()) return;
    erro("");
    let pip;
    try {
      pip = await window.documentPictureInPicture.requestWindow({ width: e.larg, height: e.alt });
    } catch (falha) {
      return erro("The browser did not open the floating window: " + falha.message);
    }
    const base = pip.document.createElement("base");
    base.href = location.href;
    pip.document.head.append(base);
    for (const folha of document.querySelectorAll('link[rel="stylesheet"]')) {
      const l = pip.document.createElement("link");
      l.rel = "stylesheet";
      l.href = folha.href;
      l.addEventListener("load", mostrar);
      pip.document.head.append(l);
    }
    pip.document.documentElement.lang = "en";
    pip.document.title = "Strip";
    pip.document.body.className = "flutua";
    pip.document.body.append(raiz);
    aberta(true);
    ouvir(pip);
    pip.addEventListener("resize", () => lembrarTamanho(pip));
    pip.addEventListener("pagehide", () => {
      fora("lugar").append(raiz);
      aberta(false);
      ouvir(window);
      mostrar();
    });
    if (pip.document.fonts && pip.document.fonts.ready) pip.document.fonts.ready.then(mostrar);
    pip.setTimeout(mostrar, 150);
  }

  function pequena() {
    const x = Math.round((screen.availLeft || 0) + (screen.availWidth - e.larg) / 2);
    window.open(endereco(true), "faixa-bloco-d", "popup=yes,width=" + e.larg + ",height=" + e.alt + ",left=" + x + ",top=" + (screen.availTop || 0));
  }

  function exemplos() {
    for (const dt of document.querySelectorAll("dt[data-exemplo]")) {
      const classe = K.classes.find((c) => String(c.n) === dt.dataset.exemplo);
      if (!classe) continue;
      dt.lang = "en";
      const corte = classe.exemplo.findIndex((i) => "pausa" in i);
      dt.append(M.linha(classe.exemplo.slice(0, corte < 0 ? classe.exemplo.length : corte).concat(dt.classList.contains("com-prosodia") ? [{ seta: "desce" }] : [])));
    }
  }

  function inicio() {
    if (pedido.get("janela")) {
      document.body.classList.add("janela-pequena");
      document.body.prepend(raiz);
      document.title = "Strip";
    }
    $("passadas").append(
      ...[1, 2, 3].map((n) => {
        const b = no("button", "", NOMES[n]);
        b.type = "button";
        b.dataset.passada = String(n);
        b.addEventListener("click", () => passada(n, false));
        return b;
      }),
    );
    $("comecar").addEventListener("click", principal);
    $("janela").addEventListener("click", principal);
    $("janela").addEventListener("wheel", rodinha, { passive: false });
    $("modo").addEventListener("click", trocarModo);
    raiz.addEventListener("click", (ev) => {
      const botao = ev.detail && ev.target.closest("button");
      if (botao) botao.blur();
    });
    $("menos").addEventListener("click", () => ritmo(-PPM.passo));
    $("mais").addEventListener("click", () => ritmo(PPM.passo));
    $("letra-menos").addEventListener("click", () => letra(-LETRA.passo));
    $("letra-mais").addEventListener("click", () => letra(LETRA.passo));
    $("fundo").addEventListener("click", () => ajustar("escura", !e.escura));
    $("prosodia").addEventListener("click", () => ajustar("prosodia", !e.prosodia));
    $("cena-antes").addEventListener("click", () => trocarCena(-1));
    $("cena-depois").addEventListener("click", () => trocarCena(1));
    fora("abrir").addEventListener("click", abrir);
    fora("pequena").addEventListener("click", pequena);
    fora("cena-de").textContent = "Opens at scene " + cena().cena + " · " + cena().titulo;
    exemplos();
    semFlutuante();
    ouvir(window);
    montar();
    mostrar();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(mostrar);
  }

  inicio();
})();

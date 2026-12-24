"use strict";

const doc = globalThis.document;
const { criar, foto, desenhar } = globalThis.visual;
const alvo = (id) => doc.getElementById(id);
const TROCA_MS = 350;
const PAUSA_DO_GASTO_MS = 700;
const CONFIRMA_MS = 8000;
const estado = { faltam: [], esperam: 0, respondidas: [], depois: new Set(), feitas: new Set(), ultima: "", atual: null, chave: "", livreEm: 0, toqueEm: 0, ocupado: false, armada: null };
const relogio = { soma: 0, desde: 0 };

function zerarRelogio() {
  relogio.soma = 0;
  relogio.desde = doc.hidden ? 0 : performance.now();
}

function tempoDeTela() {
  return Math.round(relogio.soma + (relogio.desde ? performance.now() - relogio.desde : 0));
}

function rascunho(id, texto) {
  try {
    if (texto === undefined) return localStorage.getItem("decisao-" + id) || "";
    if (texto) localStorage.setItem("decisao-" + id, texto);
    else localStorage.removeItem("decisao-" + id);
  } catch {
    return "";
  }
  return texto;
}

function falhar(texto) {
  alvo("falha").textContent = texto;
  alvo("falha").hidden = !texto;
}

async function pedir(caminho, corpo) {
  const opcoes = corpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) } : {};
  const resposta = await fetch(caminho, { ...opcoes, cache: "no-store", signal: AbortSignal.timeout(15000) });
  const lido = await resposta.json();
  if (!resposta.ok) throw new Error(lido.erro);
  return lido;
}

function motivoDaFalha(erro) {
  return erro instanceof TypeError || erro.name === "TimeoutError" ? "sem conexão com a máquina" : erro.message;
}

async function guardar(caminho, corpo, recibo) {
  if (estado.ocupado) return false;
  estado.ocupado = true;
  doc.body.classList.add("ocupado");
  const d = estado.atual;
  try {
    await pedir(caminho, { id: d.id, versao: d.versao, tela_ms: tempoDeTela(), ...corpo });
  } catch (erro) {
    falhar("Não guardei: " + motivoDaFalha(erro) + ". Toque de novo.");
    desarmar();
    return false;
  } finally {
    estado.ocupado = false;
    doc.body.classList.remove("ocupado");
  }
  falhar("");
  alvo("guardado").textContent = recibo;
  return true;
}

async function responder(corpo, recibo) {
  const { id } = estado.atual;
  if (!(await guardar("/api/responder", corpo, recibo + " ✓"))) return;
  rascunho(id, "");
  alvo("folha").close();
  estado.feitas.add(id);
  estado.ultima = id;
  await atualizar();
}

async function pular(modo) {
  const { id } = estado.atual;
  if (!(await guardar("/api/pular", { modo }, modo === "depois" ? "Fica para depois" : "Sem problema, eu explico melhor"))) return;
  if (modo === "depois") {
    estado.depois.add(id);
    estado.ultima = "";
  } else {
    estado.feitas.add(id);
    estado.ultima = id;
  }
  await atualizar();
}

async function desfazer(id) {
  if (estado.ocupado || !id) return;
  try {
    const feito = await pedir("/api/desfazer", { id });
    alvo("guardado").textContent = feito.avisado ? "Desfeito. Aviso o agente para parar" : "Desfeito";
  } catch (erro) {
    falhar("Não desfiz: " + motivoDaFalha(erro) + ".");
    return;
  }
  estado.feitas.delete(id);
  estado.depois.delete(id);
  estado.ultima = "";
  await atualizar(id);
}

function cedoDemais() {
  return estado.toqueEm < estado.livreEm;
}

function anotarToque(evento) {
  if (evento.isTrusted) estado.toqueEm = evento.timeStamp;
}

function desarmar() {
  if (!estado.armada) return;
  clearTimeout(estado.armada.volta);
  estado.armada.botao.classList.remove("armada");
  estado.armada.aviso.remove();
  estado.armada = null;
}

function armar(botao) {
  desarmar();
  const aviso = criar("span", "Toque de novo para aprovar", "aviso");
  botao.classList.add("armada");
  botao.append(aviso);
  estado.livreEm = performance.now() + PAUSA_DO_GASTO_MS;
  estado.armada = { botao, aviso, volta: setTimeout(desarmar, CONFIRMA_MS) };
}

function tocar(botao, d, o) {
  if (estado.ocupado || cedoDemais()) return;
  const confirmado = estado.armada?.botao === botao;
  if (o.aprova && !confirmado) {
    armar(botao);
    return;
  }
  desarmar();
  botao.classList.add("tocada");
  responder({ opcao: o.nome, confirmado }, o.nome).finally(() => botao.classList.remove("tocada"));
}

function rotulo(o, motivo) {
  const letra = criar("span", "", "rotulo");
  if (o.valor) letra.append(criar("b", o.valor, "valor"));
  if (o.nota) letra.append(criar("span", o.nota, "nota"));
  letra.append(criar("strong", o.nome, "nome"));
  if (motivo) letra.append(criar("span", motivo, "motivo"));
  return letra;
}

function botaoDaOpcao(d, o, i) {
  const recomendada = o.nome === d.recomendada;
  const botao = criar("button", "", "opcao" + (recomendada ? " recomendada" : ""));
  botao.type = "button";
  botao.dataset.tecla = String(i + 1);
  if (o.imagem) botao.append(foto(o.imagem, ""));
  botao.append(rotulo(o, recomendada && d.motivo), criar("kbd", String(i + 1)));
  if (recomendada) botao.append(criar("span", "★ " + (d.motivo || "eu iria nesta"), "selo"));
  botao.addEventListener("click", () => tocar(botao, d, o));
  return botao;
}

function abrirFolha(titulo, corpo, enviar) {
  desarmar();
  alvo("folha-titulo").textContent = titulo;
  alvo("folha-corpo").replaceChildren(corpo);
  alvo("folha-enviar").hidden = !enviar;
  alvo("folha-enviar").onclick = enviar;
  alvo("folha").showModal();
}

function escrever(d) {
  const texto = criar("textarea");
  texto.placeholder = "Escreva ou dite";
  texto.setAttribute("aria-label", "Sua resposta");
  texto.value = rascunho(d.id);
  texto.addEventListener("input", () => rascunho(d.id, texto.value));
  abrirFolha(d.titulo, texto, () => { if (texto.value.trim()) responder({ texto: texto.value }, "Sua resposta"); });
  texto.focus();
}

function atalho(texto, tecla, fazer) {
  const botao = criar("button", texto);
  botao.type = "button";
  if (tecla) botao.append(criar("kbd", tecla));
  botao.addEventListener("click", () => { if (!cedoDemais()) fazer(); });
  return botao;
}

function quando(iso) {
  const data = new Date(iso);
  const hora = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return data.toDateString() === new Date().toDateString() ? "até hoje, " + hora : "até " + data.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) + ", " + hora;
}

function rodape(d) {
  const pe = criar("footer");
  if (d.se_errar) pe.append(criar("p", d.se_errar, "risco"));
  const linha = criar("nav");
  linha.setAttribute("aria-label", "Outras saídas");
  if (d.saber) linha.append(atalho("Saber mais", "", () => abrirFolha(d.titulo, criar("p", d.saber))));
  if (!d.pagina) linha.append(atalho("Escrever", "", () => escrever(d)));
  linha.append(atalho("Não sei", "", () => pular("nao-sei")), atalho("Depois", "→", () => pular("depois")));
  pe.append(linha);
  return pe;
}

function escolhas(d) {
  const caixa = criar("div", "", "opcoes");
  if (d.pagina) {
    const abrir = criar("a", "Abrir", "opcao recomendada abrir");
    abrir.href = d.pagina;
    caixa.append(abrir);
    return caixa;
  }
  caixa.append(...d.opcoes.map((o, i) => botaoDaOpcao(d, o, i)));
  caixa.dataset.quantas = String(d.opcoes.length);
  return caixa;
}

function tipoDoSlide(d) {
  if (d.opcoes[0]?.imagem) return "de-imagens";
  return d.opcoes.length && d.opcoes.every((o) => o.valor) ? "com-valor" : "de-texto";
}

function pintarSlide(d) {
  const feito = [criar("h1", d.titulo)];
  if (d.prazo) feito.unshift(criar("p", quando(d.prazo), "prazo"));
  if (d.trava) feito.push(criar("p", "Parado até você responder: " + d.trava, "trava"));
  if (d.opcoes[0]?.imagem && d.motivo) feito.push(criar("p", d.recomendada + ": " + d.motivo, "por-que"));
  if (d.visual) feito.push(desenhar(d.visual, d.titulo));
  if (d.efeito) feito.push(criar("p", d.efeito, "efeito"));
  alvo("slide").className = tipoDoSlide(d);
  alvo("slide").replaceChildren(...feito, escolhas(d), rodape(d));
}

function linhaRespondida(d) {
  const linha = criar("li");
  const botao = criar("button", "Desfazer");
  botao.type = "button";
  botao.setAttribute("aria-label", "Desfazer: " + d.titulo);
  botao.addEventListener("click", () => desfazer(d.id));
  linha.append(criar("span", d.titulo), criar("b", d.resposta.slice(0, 80)), botao);
  return linha;
}

function pintarFim() {
  const feito = [criar("h1", "Acabou.")];
  if (estado.depois.size) {
    const botao = criar("button", "Ver as que deixei para depois (" + estado.depois.size + ")", "opcao");
    botao.type = "button";
    botao.addEventListener("click", () => { estado.depois.clear(); mostrar(); });
    feito.push(botao);
  }
  if (estado.esperam) feito.push(criar("p", estado.esperam === 1 ? "Mais 1 fica para amanhã." : "Mais " + estado.esperam + " ficam para amanhã."));
  if (estado.respondidas.length) {
    const gaveta = criar("details");
    const lista = criar("ul");
    lista.append(...estado.respondidas.map(linhaRespondida));
    gaveta.append(criar("summary", "Respondidas (" + estado.respondidas.length + ")"), lista);
    feito.push(gaveta);
  }
  alvo("slide").className = "fim";
  alvo("slide").replaceChildren(...feito);
  doc.dispatchEvent(new Event("acabou"));
}

function escolherAtual(primeiro) {
  const naFila = estado.faltam.filter((d) => !estado.depois.has(d.id));
  return naFila.find((d) => d.id === primeiro) || naFila.find((d) => d.id === estado.atual?.id) || naFila[0] || null;
}

function mostrar(primeiro) {
  const d = escolherAtual(primeiro);
  const chave = JSON.stringify([d, d ? 0 : [estado.respondidas, estado.esperam, estado.depois.size]]);
  estado.atual = d;
  const passaram = estado.feitas.size + estado.depois.size;
  alvo("conta").textContent = d ? passaram + 1 + " de " + (estado.feitas.size + estado.faltam.length) : "";
  alvo("desfazer").hidden = !estado.ultima;
  if (chave === estado.chave) return;
  estado.chave = chave;
  desarmar();
  if (d) pintarSlide(d);
  else pintarFim();
  estado.livreEm = performance.now() + TROCA_MS;
  zerarRelogio();
  alvo("slide").focus({ preventScroll: true });
}

async function atualizar(primeiro) {
  let lido;
  try {
    lido = await pedir("/api/lista");
  } catch (erro) {
    falhar("Não consegui abrir as decisões: " + motivoDaFalha(erro) + ".");
    return;
  }
  Object.assign(estado, { faltam: lido.faltam, esperam: lido.esperam, respondidas: lido.respondidas });
  doc.body.dataset.cara = lido.cara;
  mostrar(primeiro);
}

const TECLAS = {
  ArrowRight: () => { if (estado.atual && !cedoDemais()) pular("depois"); },
  ArrowLeft: () => desfazer(estado.ultima),
  Enter: () => alvo("slide").querySelector(".recomendada")?.click(),
};

function naoEhParaMim(evento) {
  const comTecla = evento.ctrlKey || evento.metaKey || evento.altKey || evento.repeat;
  const noBotao = evento.key === "Enter" && evento.target.closest("button, a, summary");
  return comTecla || alvo("folha").open || noBotao;
}

function gestoDa(tecla) {
  const numerada = /^[1-3]$/.test(tecla) && alvo("slide").querySelector('[data-tecla="' + tecla + '"]');
  return numerada ? () => numerada.click() : TECLAS[tecla];
}

function teclar(evento) {
  const fazer = naoEhParaMim(evento) ? null : gestoDa(evento.key);
  if (!fazer) return;
  evento.preventDefault();
  fazer();
}

alvo("desfazer").addEventListener("click", () => desfazer(estado.ultima));
alvo("folha-fechar").addEventListener("click", () => alvo("folha").close());
for (const tipo of ["click", "keydown"]) doc.addEventListener(tipo, anotarToque, true);
doc.addEventListener("keydown", teclar);
globalThis.addEventListener("pageshow", () => atualizar());
doc.addEventListener("visibilitychange", () => {
  if (doc.hidden) {
    relogio.soma = tempoDeTela();
    relogio.desde = 0;
    return;
  }
  relogio.desde = performance.now();
  atualizar();
});

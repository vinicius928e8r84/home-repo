"use strict";

const doc = globalThis.document;
const { criar, desenhar } = globalThis.visual;
const { envio, comparar, notas, recibo, anotador, fim } = globalThis;
const alvo = (id) => doc.getElementById(id);
const TROCA_MS = 350;
const MARCA_MS = 650;
const PAUSA_DO_GASTO_MS = 700;
const CONFIRMA_MS = 8000;
const RELER_MS = 4000;
const estado = { faltam: [], esperam: 0, respondidas: [], depois: new Set(), feitas: new Set(), ultima: "", atual: null, trocando: "", chave: "", livreEm: 0, toqueEm: 0, ocupado: false, armada: null, comparador: null, volta: "", semLista: false };
const relogio = { soma: 0, desde: 0 };

function zerarRelogio() {
  relogio.soma = 0;
  relogio.desde = doc.hidden ? 0 : performance.now();
}

function tempoDeTela() {
  return Math.round(relogio.soma + (relogio.desde ? performance.now() - relogio.desde : 0));
}

function rascunho(id, texto) {
  return envio.guardado("decisao-" + id, texto) || "";
}

function falhar(texto) {
  alvo("falha").textContent = texto;
  alvo("falha").hidden = !texto;
}

function pendentes() {
  return envio.fila().filter((i) => i.tipo === "resposta");
}

function respostas() {
  const presas = pendentes().map((i) => ({ ...i.cartao, resposta: i.corpo.opcao || i.corpo.texto, imagens: [], quantas: i.quantas, escolha: i.corpo.opcao || "", pendente: i }));
  const ids = new Set(presas.map((r) => r.id));
  return [...presas, ...estado.respondidas.filter((r) => !ids.has(r.id))];
}

function ocupar(sim) {
  estado.ocupado = sim;
  doc.body.classList.toggle("ocupado", sim);
}

function versaoAtual(d) {
  const salva = estado.trocando && estado.respondidas.find((r) => r.id === d.id);
  return salva ? { versao: salva.quando, trocar: true } : { versao: d.versao, trocar: Boolean(d.trocar) };
}

function marcarTocada(texto) {
  const tocada = alvo("slide").querySelector(".tocada");
  if (!tocada) return;
  tocada.querySelector(".estado")?.remove();
  tocada.append(criar("span", texto, "estado"));
}

async function responder(corpo, fotos) {
  if (estado.ocupado) return;
  const d = estado.atual;
  const vale = versaoAtual(d);
  ocupar(true);
  marcarTocada("Salvando");
  const item = { ...fotos, tipo: "resposta", caminho: "/api/responder", cartao: { ...d, notas: [], trocar: vale.trocar }, corpo: { id: d.id, tela_ms: tempoDeTela(), ...vale, ...corpo } };
  const volta = await envio.enviar(item);
  const seguiu = volta.ok || (volta.guardou && !volta.recusada);
  if (seguiu) {
    marcarTocada(volta.ok ? "Salva ✓" : "NÃO enviada");
    await new Promise((pronto) => setTimeout(pronto, MARCA_MS));
  }
  ocupar(false);
  await depoisDeResponder(d, volta, seguiu);
}

async function depoisDeResponder(d, volta, seguiu) {
  if (!seguiu) {
    envio.tirar(volta.evento);
    marcarTocada("NÃO enviada");
    falhar("NÃO enviada: " + volta.motivo + ". Toque de novo.");
    await atualizar();
    return;
  }
  if (volta.ok) for (const nome of [d.id, d.id + "-imagens"]) rascunho(nome, "");
  falhar("");
  alvo("folha").close();
  Object.assign(estado, { ultima: d.id, trocando: "" });
  estado.feitas.add(d.id);
  if (volta.ok) estado.respondidas = [volta.feito.respondida, ...estado.respondidas.filter((r) => r.id !== d.id)];
  mostrar();
  await atualizar();
}

async function pular(modo) {
  if (estado.ocupado || estado.trocando) return;
  const d = estado.atual;
  ocupar(true);
  try {
    await envio.pedir("/api/pular", { id: d.id, versao: d.versao, tela_ms: tempoDeTela(), modo });
  } catch (erro) {
    falhar("NÃO enviada: " + envio.motivo(erro) + ". Toque de novo.");
    return;
  } finally {
    ocupar(false);
  }
  falhar("");
  (modo === "depois" ? estado.depois : estado.feitas).add(d.id);
  estado.ultima = "";
  await atualizar();
  avisar(modo === "depois" ? "Fica para depois" : "Salvo: você não sabe ✓");
}

function avisar(texto) {
  estado.aviso = texto;
  alvo("guardado").textContent = texto;
  alvo("guardado").classList.toggle("nao", texto.includes("NÃO"));
}

async function desfazer(id, versao) {
  if (estado.ocupado) return;
  try {
    await envio.pedir("/api/desfazer", { id, versao });
  } catch (erro) {
    falhar("NÃO desfiz: " + envio.motivo(erro) + ".");
    return;
  }
  estado.feitas.delete(id);
  estado.depois.delete(id);
  Object.assign(estado, { ultima: "", trocando: "" });
  await atualizar(id);
  avisar("Desfeita ✓");
}

function trocar(id) {
  if (estado.ocupado || !id || cedoDemais()) return;
  estado.trocando = id;
  mostrar();
}

function largarTroca() {
  estado.trocando = "";
  mostrar();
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
  if (estado.trocando && o.nome === d.escolha) {
    largarTroca();
    return;
  }
  if (o.confirma && !confirmado) {
    armar(botao);
    return;
  }
  desarmar();
  botao.classList.add("tocada");
  responder({ opcao: o.nome, confirmado }).finally(() => botao.classList.remove("tocada"));
}

function rotulo(o, motivo) {
  const letra = criar("span", "", "rotulo");
  letra.append(criar("strong", o.nome, "nome"));
  if (motivo) letra.append(criar("span", motivo, "motivo"));
  return letra;
}

function botaoDaOpcao(d, o, i) {
  const recomendada = o.nome === d.recomendada;
  const escolhida = o.nome === d.escolha;
  const botao = criar("button", "", "opcao" + (recomendada ? " recomendada" : "") + (escolhida ? " escolhida" : ""));
  botao.type = "button";
  Object.assign(botao.dataset, { tecla: String(i + 1), anota: "botão", opcao: o.nome });
  botao.append(rotulo(o, recomendada && d.motivo), criar("kbd", String(i + 1)));
  if (escolhida) botao.append(criar("span", "Escolhida ✓", "estado"));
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

function fotosDa(d, campo, onde) {
  if (!globalThis.Anexo) return { quantas: () => 0, soltar: () => {} };
  const marca = d.id + "-imagens";
  const guardadas = rascunho(marca) || d.pendente?.quantas;
  let peca = null;
  const quantas = () => peca.ids().length + peca.pendentes();
  peca = globalThis.Anexo.montar({ campo, onde, solta: alvo("folha"), chave: "resposta-" + d.id, mudou: () => { if (peca) rascunho(marca, quantas() ? "1" : ""); } });
  if (!guardadas) peca.carregar(d.escolha ? [] : d.imagens || []);
  return { quantas, soltar: peca.soltar };
}

function escrever(d) {
  const texto = criar("textarea");
  texto.placeholder = "Escreva ou dite";
  texto.setAttribute("aria-label", "Sua resposta");
  texto.value = rascunho(d.id) || (d.escolha ? "" : d.resposta || "");
  texto.addEventListener("input", () => rascunho(d.id, texto.value));
  const corpo = criar("div");
  corpo.append(texto);
  const fotos = fotosDa(d, texto, corpo);
  const mandar = () => {
    const quantas = fotos.quantas();
    if (texto.value.trim() || quantas) responder({ texto: texto.value }, { quantas, chave: "resposta-" + d.id });
  };
  abrirFolha(d.titulo, corpo, mandar);
  alvo("folha").addEventListener("close", fotos.soltar, { once: true });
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

function pintarPinos() {
  const d = estado.atual && comNotas(estado.atual);
  const quantas = d ? notas.todas(d).length : notasDoFim().length;
  notas.pinos(d, anotador.abrir);
  anotador.pintar(quantas);
}

function comNotas(d) {
  return [...estado.faltam, ...estado.respondidas].find((x) => x.id === d.id) || d;
}

function notasDoFim() {
  const ids = new Set();
  const decisoes = [...estado.respondidas, ...estado.faltam].filter((d) => !ids.has(d.id) && ids.add(d.id));
  return notas.lista(decisoes);
}

function vizinha(passo) {
  const i = estado.faltam.findIndex((d) => d.id === estado.atual?.id);
  anotador.fechar();
  if (i < 0 || estado.faltam.length < 2) return;
  mostrar(estado.faltam.at((i + passo) % estado.faltam.length).id);
}

function deQualDecisao(tocado) {
  return estado.atual?.id || tocado.closest("[data-decisao]")?.dataset.decisao || respostas()[0]?.id || "";
}

function marcada(peca, nome) {
  peca.dataset.anota = nome;
  return peca;
}

function rodape(d) {
  const pe = criar("footer");
  if (d.se_errar) pe.append(marcada(criar("p", d.se_errar, "risco"), "se der errado"));
  const linha = criar("nav");
  linha.setAttribute("aria-label", "Outras saídas");
  if (d.saber) linha.append(atalho("Saber mais", "", () => abrirFolha(d.titulo, criar("p", d.saber))));
  if (!d.pagina) linha.append(atalho("Escrever", "", () => escrever(d)));
  if (!estado.trocando) linha.append(atalho("Não sei", "", () => pular("nao-sei")), atalho("Depois", "→", () => pular("depois")));
  else linha.append(...(d.pendente ? [] : [atalho("Desfazer", "", () => desfazer(d.id, d.versao))]), atalho("Voltar", "", largarTroca));
  pe.append(linha, navegar());
  return pe;
}

function navegar() {
  const linha = criar("nav", "", "so-anotando");
  linha.setAttribute("aria-label", "Outras perguntas");
  if (estado.faltam.length > 1 && !estado.trocando) linha.append(atalho("← Anterior", "", () => vizinha(-1)), atalho("Próxima →", "", () => vizinha(1)));
  for (const botao of linha.children) botao.dataset.livre = "";
  return linha;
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
  if (comparar.tipoDe(d)) return "de-comparar";
  return "de-texto";
}

function pintarSlide(d) {
  const feito = [marcada(criar("h1", d.titulo), "pergunta")];
  const compara = comparar.tipoDe(d);
  if (d.prazo) feito.unshift(criar("p", quando(d.prazo), "prazo"));
  if (d.trava) feito.push(criar("p", "Parado até você responder: " + d.trava, "trava"));
  if (d.visual) feito.push(marcada(desenhar(d.visual, d.titulo), "imagem"));
  estado.comparador = compara ? comparar.montar(d, d.escolha || d.recomendada) : null;
  if (compara) feito.push(estado.comparador.caixa);
  if (d.efeito) feito.push(marcada(criar("p", d.efeito, "efeito"), "efeito"));
  alvo("slide").className = tipoDoSlide(d);
  alvo("slide").replaceChildren(...feito, escolhas(d), rodape(d));
}

function pintarFim() {
  estado.comparador = null;
  alvo("slide").className = "fim";
  alvo("slide").replaceChildren(...fim.pintar({
    respostas: respostas(), depois: estado.depois.size, esperam: estado.esperam, lista: notasDoFim(), volta: estado.volta, falhar, trocar,
    verDepois: () => { estado.depois.clear(); mostrar(); },
  }));
  doc.dispatchEvent(new Event("acabou"));
}

function escolherAtual(primeiro) {
  const troca = estado.trocando && respostas().find((r) => r.id === estado.trocando);
  if (troca) return troca;
  estado.trocando = "";
  const presas = new Set(pendentes().map((i) => i.corpo.id));
  const pedida = estado.faltam.find((d) => d.id === (primeiro || (anotador.ligado() && estado.atual?.id)));
  if (pedida && !presas.has(pedida.id)) return pedida;
  const naFila = estado.faltam.filter((d) => !estado.depois.has(d.id) && !presas.has(d.id));
  return naFila.find((d) => d.id === estado.atual?.id) || naFila[0] || null;
}

function contar(d) {
  if (!d) return "";
  if (estado.trocando) return "Trocar";
  const presas = pendentes().map((i) => i.corpo.id);
  const total = new Set([...estado.feitas, ...presas, ...estado.faltam.map((f) => f.id)]).size;
  const passaram = new Set([...estado.feitas, ...presas, ...estado.depois]).size;
  return passaram + 1 + " de " + total;
}

function acertarAviso() {
  if (estado.aviso?.includes("NÃO") && !notas.presas().length) avisar("Notas salvas ✓");
  alvo("guardado").classList.toggle("nao", Boolean(estado.aviso?.includes("NÃO")));
}

function pintarTopo(d) {
  acertarAviso();
  alvo("conta").textContent = contar(d);
  const ultima = d && !estado.trocando && respostas().find((r) => r.id === estado.ultima);
  alvo("trocar").hidden = !ultima;
  if (ultima) alvo("guardado").replaceChildren(recibo.curto(ultima.escolha || "Seu texto", ultima.passos, ultima.pendente));
  else alvo("guardado").textContent = estado.aviso || (anotador.ligado() ? "Toque onde quiser" : "");
}

function chaveDe(d) {
  if (d) return JSON.stringify([estado.trocando, { ...d, notas: 0, passos: 0, pendente: Boolean(d.pendente) }]);
  return JSON.stringify([respostas(), estado.esperam, estado.depois.size, notasDoFim(), estado.volta]);
}

function escrevendoAqui() {
  return anotador.aberta() || alvo("folha").open;
}

function mostrar(primeiro) {
  if (escrevendoAqui()) {
    pintarPinos();
    return;
  }
  const d = escolherAtual(primeiro);
  const mudou = d?.id !== estado.atual?.id;
  const chave = chaveDe(d);
  estado.atual = d;
  if (chave !== estado.chave) {
    estado.chave = chave;
    trocarTela(d, mudou);
  }
  pintarTopo(d);
  pintarPinos();
}

function trocarTela(d, mudou) {
  desarmar();
  if (d) pintarSlide(d);
  else pintarFim();
  if (!mudou) return;
  estado.aviso = "";
  estado.livreEm = performance.now() + TROCA_MS;
  zerarRelogio();
  if (!doc.activeElement?.closest("textarea, input")) alvo("slide").focus({ preventScroll: true });
}

function recolherRecusadas() {
  for (const i of pendentes().filter((p) => p.recusada)) {
    envio.tirar(i.corpo.evento);
    falhar("NÃO enviada (" + i.cartao.titulo + "): " + i.falhou + ". Responda de novo.");
  }
}

async function atualizar(primeiro) {
  let lido;
  try {
    lido = await envio.pedir("/api/lista");
  } catch (erro) {
    estado.semLista = true;
    falhar(erro.recusada ? "Não consegui ler as decisões: " + erro.message + "." : "Sem conexão. O que você tocar fica guardado aqui.");
    if (estado.chave && !estado.ocupado) mostrar(primeiro);
    return;
  }
  if (estado.ocupado) return;
  if (estado.semLista) falhar("");
  estado.semLista = false;
  recolherRecusadas();
  Object.assign(estado, { faltam: lido.faltam, esperam: lido.esperam, respondidas: lido.respondidas, volta: lido.volta || "" });
  mostrar(primeiro);
}

function reler() {
  setTimeout(async () => {
    if (!doc.hidden && !estado.ocupado) await atualizar();
    reler();
  }, RELER_MS);
}

function setaLateral(passo, fora) {
  if (estado.comparador?.cheia()) estado.comparador.ver(passo);
  else fora();
}

const TECLAS = {
  ArrowRight: () => setaLateral(1, () => { if (estado.atual && !cedoDemais()) pular("depois"); }),
  ArrowLeft: () => setaLateral(-1, () => trocar(estado.ultima)),
  Enter: () => alvo("slide").querySelector(".escolhida, .recomendada")?.click(),
  a: () => anotador.ligar(true),
  Escape: () => { if (estado.comparador?.cheia()) estado.comparador.sair(); },
};

const ANOTANDO = {
  arrowright: () => setaLateral(1, () => vizinha(1)),
  arrowleft: () => setaLateral(-1, () => vizinha(-1)),
  a: () => anotador.ligar(false),
  escape: () => anotador.ligar(false),
};

function naoEhParaMim(evento) {
  const comTecla = evento.ctrlKey || evento.metaKey || evento.altKey || evento.repeat;
  const escrevendo = evento.target.closest("textarea, input, select, [contenteditable], .cv-casa");
  const noBotao = evento.key === "Enter" && evento.target.closest("button, a, summary");
  return comTecla || escrevendo || noBotao;
}

function gestoDa(tecla) {
  const numerada = /^[1-3]$/.test(tecla) && alvo("slide").querySelector('[data-tecla="' + tecla + '"]');
  return numerada ? () => numerada.click() : TECLAS[tecla];
}

function teclar(evento) {
  const gesto = anotador.ligado() ? ANOTANDO[evento.key.toLowerCase()] : gestoDa(evento.key.length === 1 ? evento.key.toLowerCase() : evento.key);
  const fazer = naoEhParaMim(evento) ? null : gesto;
  if (!fazer || escrevendoAqui() || cedoDemais()) return;
  evento.preventDefault();
  fazer();
}

alvo("trocar").addEventListener("click", () => trocar(estado.ultima));
alvo("folha-fechar").addEventListener("click", () => alvo("folha").close());
alvo("folha").addEventListener("close", () => { if (estado.chave && !estado.ocupado) mostrar(); });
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
for (const tipo of ["resize", "scroll"]) globalThis.addEventListener(tipo, pintarPinos);
doc.addEventListener("mexeu", pintarPinos);
envio.aoSair(() => atualizar());
anotador.comecar({
  decisao: deQualDecisao, falhar, dizer: avisar,
  mudou: (reler) => {
    desarmar();
    if (reler) return atualizar();
    if (estado.chave) mostrar();
    return null;
  },
});
envio.tentar();
reler();
globalThis.Conversa?.montar({ assunto: () => estado.atual?.titulo || "Fim das decisões" });

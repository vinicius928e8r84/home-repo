"use strict";

const doc = globalThis.document;
const VOLTA_MS = 10000;
const RECIBO_MS = 30000;
const APROVA = { gasto: "Aprovar o gasto", publicar: "Aprovar e publicar", merge: "Aprovar e juntar" };
const alvo = (id) => doc.getElementById(id);
const estado = { cartoes: new Map(), recibo: 0, desfazer: "" };

function criar(nome, texto, classe) {
  const feito = doc.createElement(nome);
  if (texto) feito.textContent = texto;
  if (classe) feito.className = classe;
  return feito;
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

function motivo(erro) {
  return erro instanceof TypeError || erro.name === "TimeoutError" ? "sem conexão com a máquina" : erro.message;
}

function mostrarRecibo(texto, id) {
  alvo("recibo").querySelector("span").textContent = texto;
  alvo("recibo").querySelector("button").hidden = !id;
  alvo("recibo").hidden = false;
  estado.desfazer = id;
  clearTimeout(estado.recibo);
  estado.recibo = setTimeout(() => { alvo("recibo").hidden = true; }, RECIBO_MS);
}

function quando(iso) {
  const data = new Date(iso);
  const hora = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (data.toDateString() === new Date().toDateString()) return "hoje, " + hora;
  return data.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) + ", " + hora;
}

async function enviar(cartao, dados) {
  const botoes = cartao.querySelectorAll("button");
  botoes.forEach((botao) => { botao.disabled = true; });
  try {
    await pedir("/api/responder", { id: dados.id, versao: dados.versao, opcao: dados.opcao, texto: cartao.querySelector("textarea").value, confirmado: dados.confirmado });
  } catch (erro) {
    botoes.forEach((botao) => { botao.disabled = false; });
    falhar("Não guardei a resposta: " + motivo(erro) + ". O que você escreveu continua aqui.");
    return;
  }
  rascunho(dados.id, "");
  falhar("");
  mostrarRecibo("Recebido.", dados.id);
  await atualizar();
}

function pedirSim(cartao, dados) {
  const botoes = cartao.querySelector(".botoes");
  const antes = [...botoes.children];
  const sim = criar("button", APROVA[dados.tipo], "principal");
  const voltar = criar("button", "Voltar");
  sim.addEventListener("click", () => enviar(cartao, { ...dados, confirmado: true }));
  voltar.addEventListener("click", () => botoes.replaceChildren(...antes));
  botoes.replaceChildren(voltar, sim);
}

function botaoDaOpcao(cartao, d, opcao) {
  const botao = criar("button", opcao, opcao === d.recomendada ? "principal" : "");
  if (opcao === d.recomendada && d.opcoes.length > 1) botao.append(criar("small", "Recomendado"));
  const dados = { id: d.id, versao: d.versao, tipo: d.tipo, opcao };
  const pedeSim = d.tipo && !/^n[ãa]o$/i.test(opcao);
  botao.addEventListener("click", () => (pedeSim ? pedirSim(cartao, dados) : enviar(cartao, dados)));
  return botao;
}

function campo(cartao, d) {
  const texto = criar("textarea");
  const mandar = criar("button", "Enviar só o texto");
  texto.rows = 1;
  texto.placeholder = "Escreva ou dite, se quiser";
  texto.setAttribute("aria-label", "Escreva ou dite sobre: " + d.titulo);
  texto.value = rascunho(d.id);
  mandar.hidden = !texto.value.trim();
  texto.addEventListener("input", () => {
    rascunho(d.id, texto.value);
    mandar.hidden = !texto.value.trim();
  });
  mandar.addEventListener("click", () => enviar(cartao, { id: d.id, versao: d.versao }));
  return [texto, mandar];
}

function explicacao(d) {
  if (!d.texto) return [];
  if (d.texto.length < 240) return [criar("p", d.texto)];
  const feito = criar("details");
  feito.append(criar("summary", "Ler a pergunta inteira"), criar("p", d.texto));
  return [feito];
}

function montarCartao(d) {
  const cartao = criar("article");
  const botoes = criar("div", "", "botoes");
  if (d.prazo) cartao.append(criar("p", (new Date(d.prazo) < new Date() ? "Venceu: " : "Até ") + quando(d.prazo), "prazo"));
  cartao.append(criar("h2", d.titulo), ...explicacao(d));
  if (d.trava) cartao.append(criar("p", "Parado até você responder: " + d.trava));
  if (d.efeito) cartao.append(criar("p", "Se você aprovar: " + d.efeito, "efeito"));
  if (d.recomenda) cartao.append(criar("p", "Recomendo: " + d.recomenda));
  if (d.pagina) {
    const abrir = criar("a", "Abrir", "abrir principal");
    abrir.href = d.pagina;
    botoes.append(abrir);
    cartao.append(botoes);
    return cartao;
  }
  const [texto, mandar] = campo(cartao, d);
  botoes.append(...d.opcoes.map((opcao) => botaoDaOpcao(cartao, d, opcao)));
  cartao.append(botoes, texto, mandar);
  return cartao;
}

function pintarFaltam(faltam) {
  const novos = new Map();
  for (const d of faltam) {
    const chave = JSON.stringify(d);
    novos.set(chave, estado.cartoes.get(chave) || montarCartao(d));
  }
  for (const [chave, cartao] of estado.cartoes) if (!novos.has(chave)) cartao.remove();
  [...novos.values()].forEach((cartao, i) => {
    const naVez = alvo("faltam").children[i];
    if (naVez !== cartao) alvo("faltam").insertBefore(cartao, naVez || null);
  });
  estado.cartoes = novos;
}

async function desfazer(id) {
  try {
    const feito = await pedir("/api/desfazer", { id });
    mostrarRecibo(feito.avisado ? "Desfeito. O agente vai receber o aviso para parar; o que ele já fez não volta sozinho." : "Desfeito antes de chegar ao agente.", "");
  } catch (erro) {
    falhar("Não desfiz: " + motivo(erro) + ".");
    return;
  }
  await atualizar();
}

function pintarRespondidas(respondidas) {
  const chave = JSON.stringify(respondidas);
  if (alvo("respondidas").dataset.chave === chave) return;
  alvo("respondidas").dataset.chave = chave;
  alvo("respondidas").replaceChildren(...respondidas.map((d) => {
    const cartao = criar("article");
    const botao = criar("button", "Desfazer");
    botao.setAttribute("aria-label", "Desfazer a resposta de: " + d.titulo);
    botao.addEventListener("click", () => desfazer(d.id));
    cartao.append(criar("h2", d.titulo), criar("p", d.resposta.length > 300 ? d.resposta.slice(0, 300) + "…" : d.resposta), botao);
    return cartao;
  }));
}

async function atualizar() {
  let lido;
  try {
    lido = await pedir("/api/lista");
  } catch (erro) {
    falhar("Não consegui atualizar a lista: " + motivo(erro) + ".");
    return;
  }
  if (alvo("falha").textContent.startsWith("Não consegui atualizar")) falhar("");
  pintarFaltam(lido.faltam);
  pintarRespondidas(lido.respondidas);
  alvo("quantas").textContent = lido.faltam.length ? "(" + lido.faltam.length + ")" : "";
  alvo("vazio").hidden = lido.faltam.length > 0;
  alvo("esperam").hidden = !lido.esperam;
  alvo("esperam").textContent = lido.esperam === 1 ? "Mais 1 fica para amanhã." : "Mais " + lido.esperam + " ficam para amanhã.";
  alvo("feitas").hidden = !lido.respondidas.length;
}

alvo("recibo").querySelector("button").addEventListener("click", () => desfazer(estado.desfazer));
globalThis.addEventListener("pageshow", atualizar);
doc.addEventListener("visibilitychange", () => { if (!doc.hidden) atualizar(); });
setInterval(() => { if (!doc.hidden) atualizar(); }, VOLTA_MS);

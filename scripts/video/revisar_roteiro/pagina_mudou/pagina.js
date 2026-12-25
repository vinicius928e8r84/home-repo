import { fechar, marcar, montar } from "./anotar.js";
import { aoMudar, comecar, enviar, estado, mexer, situacao, vivas } from "./guardar.js";
import { anota, botao, cartao, el, partes, rico } from "./pecas.js";

const LUGAR = "roteiro-v3-lugar";
const alvo = (id) => document.getElementById(id);
const dados = await (await fetch("/dados.json", { cache: "no-store" })).json();
const cenas = new Map(dados.cenas.map((c) => [c.id, c]));
const comNota = dados.cenas.filter((c) => dados.cartoes.some((k) => k.cena === c.id));
const passos = [...dados.perguntas.map((p) => ({ tipo: "pergunta", id: p.id, p })), ...comNota.map((c) => ({ tipo: "cena", id: c.id, c })), { tipo: "alem", id: "alem" }];
let onde = "";
let mandando = false;

const passoDe = (nome) => Math.max(0, passos.findIndex((p) => p.id === nome));

function lembrar(nome) {
  try { localStorage.setItem(LUGAR, nome); } catch { onde = nome; }
}

function ir(nome) {
  fechar();
  if (location.hash === "#" + nome) desenhar();
  else location.hash = nome;
}

function andar(i) {
  const e = el("div", "andar livre");
  if (i > 0) e.append(botao("Voltar", "", () => ir(passos[i - 1].id)));
  const depois = passos[i + 1];
  const rotulo = { cena: "Próxima cena", pergunta: "Próxima", alem: "O que mais mudou" };
  e.append(depois ? botao(rotulo[depois.tipo], "forte", () => ir(depois.id)) : botao("Terminei", "forte", () => ir("fim")));
  return e;
}

function responder(p, novo) {
  const antes = estado.respostas[p.id] || {};
  mexer("respostas", p.id, { pergunta: p.pergunta, opcao: antes.opcao || "", texto: antes.texto || "", versao: dados.versao, ...novo });
}

function opcoes(p, i) {
  const dada = estado.respostas[p.id]?.opcao;
  return el("div", "opcoes", ...p.opcoes.map((o) => {
    const classe = o.nome === dada ? " escolhida" : o.recomendada && !dada ? " recomendada" : "";
    const b = botao(o.nome, "opcao" + classe, () => {
      responder(p, { opcao: o.nome === dada ? "" : o.nome });
      if (o.nome === dada) desenhar(); else ir(passos[i + 1].id);
    });
    const dica = [o.nome === dada && "Sua resposta. Toque para tirar", o.recomendada && o.nome !== dada && "Recomendada"].filter(Boolean)[0];
    if (dica) b.append(el("small", "", dica));
    return anota(b, "pergunta-" + p.id + "/" + o.nome);
  }));
}

function telaPergunta({ p }, i) {
  const campo = el("textarea");
  campo.rows = 2;
  campo.maxLength = 5000;
  campo.value = estado.respostas[p.id]?.texto || "";
  campo.addEventListener("input", () => responder(p, { texto: campo.value }));
  const pular = botao(estado.respostas[p.id]?.opcao || campo.value ? "Seguir" : "Deixar em branco", "", () => ir(passos[i + 1].id));
  campo.addEventListener("input", () => { pular.textContent = "Seguir"; });
  return [
    el("p", "passo", "Pergunta " + (i + 1) + " de " + dados.perguntas.length),
    anota(el("h1", "", p.pergunta), "pergunta-" + p.id),
    el("div", "mostra", ...p.mostra.map((m, n) => anota(el("div", "quadro", el("span", "", m.rotulo), el("b", "", m.texto)), "pergunta-" + p.id + "/quadro-" + n))),
    el("p", "", p.motivo),
    opcoes(p, i),
    el("label", "livre", "Ou diga do seu jeito", campo),
    el("div", "andar livre", ...(i ? [botao("Voltar", "", () => ir(passos[i - 1].id))] : []), pular),
  ];
}

function escolherCena(atual) {
  const s = el("select", "livre");
  s.setAttribute("aria-label", "Ir para outra cena");
  comNota.forEach((c, n) => s.add(new Option(n + 1 + ". " + c.pt, c.id, false, c.id === atual)));
  s.addEventListener("change", () => ir(s.value));
  return s;
}

function telaCena({ c }, i) {
  const n = comNota.indexOf(c);
  return [
    el("p", "passo", "Cena " + (n + 1) + " de " + comNota.length + " com nota sua"),
    escolherCena(c.id),
    anota(el("div", "", el("h1", "", c.pt), el("p", "pt", c.en)), c.id),
    ...(n ? [] : [el("p", "", "Só anote o que não gostar. O que ficar sem nota segue como está.")]),
    ...dados.cartoes.filter((k) => k.cena === c.id).map((k) => cartao(k, cenas)),
    andar(i),
  ];
}

function telaAlem(_, i) {
  const lista = el("ul", "alem", ...dados.alem.map((a, n) => anota(el("li", a.nivel === 2 ? "dentro" : "", ...rico(a.texto)), "alem-" + n)));
  const outras = dados.sem_nota.map((id) => botao(cenas.get(id).pt, "", () => ir("tudo/" + id)));
  return [el("h1", "", "O que mudou além das suas notas"), lista, el("h2", "", "Cenas que mudaram sem nota sua"), el("div", "opcoes livre", ...outras), andar(i)];
}

function telaTudo() {
  const link = el("a", "livre", "Abrir a versão anterior, com as suas notas");
  link.href = dados.anterior;
  link.target = "_blank";
  link.rel = "noopener";
  const inteira = (id) => {
    const c = cenas.get(id);
    const e = el("section", "cena", anota(el("div", "", el("h2", "", c.pt), el("p", "pt", c.en)), c.id), ...partes(c, null, true));
    e.id = "cena-" + id;
    return e;
  };
  return [el("h1", "", "O roteiro inteiro"), el("p", "", "O risco verde marca o que mudou."), link,
    ...dados.blocos.flatMap((b) => [el("h1", "bloco", b.pt), ...b.cenas.map(inteira)])];
}

function resumo() {
  const linhas = dados.perguntas.map((p) => {
    const r = estado.respostas[p.id] || {};
    return el("div", "quadro", el("span", "", p.pergunta), el("b", "", [r.opcao, r.texto].filter(Boolean).join(". ") || "Em branco"));
  });
  const n = vivas().length;
  return [...linhas, el("div", "quadro", el("span", "", "Notas novas"), el("b", "", n ? String(n) : "Nenhuma"))];
}

async function encerrar() {
  if (mandando) return;
  mandando = true;
  desenhar();
  const falta = () => vivas().some(([, n]) => n.faltaImagem);
  const foi = !falta() && await enviar("/api/encerrar") && !situacao().quantas;
  mandando = false;
  if (foi) ir("chegou");
  else desenhar(falta() ? "Uma imagem ainda está subindo. Toque de novo daqui a pouco." : "NÃO enviada: " + (situacao().falhou || "ainda falta uma nota") + ". Está guardada aqui. Toque de novo.");
}

function telaFim(erro) {
  const b = botao(mandando ? "Enviando" : "Encerrar e enviar", "opcao forte", encerrar);
  b.disabled = mandando;
  const aviso = el("p", "ruim", erro || "");
  aviso.hidden = !erro;
  aviso.setAttribute("role", "alert");
  return [el("h1", "", "Encerrar a revisão?"), ...resumo(), aviso, el("div", "opcoes livre", b, botao("Voltar para as cenas", "", () => ir(comNota[0].id)))];
}

function telaChegou() {
  return [el("div", "chegou livre", el("h1", "", "Pronto, chegou!"), el("p", "", "Suas respostas e notas estão guardadas. O chief recebe o aviso. Pode fechar."),
    botao("Quero mudar algo", "", () => ir(passos[0].id)))];
}

function conteudo(nome, erro) {
  if (nome.startsWith("tudo")) return telaTudo();
  if (nome === "fim") return telaFim(erro);
  if (nome === "chegou") return telaChegou();
  const i = passoDe(nome);
  return { pergunta: telaPergunta, cena: telaCena, alem: telaAlem }[passos[i].tipo](passos[i], i);
}

function desenhar(erro = "") {
  onde = location.hash.slice(1) || passos[0].id;
  alvo("tela").replaceChildren(...conteudo(onde, erro));
  const noTudo = onde.startsWith("tudo");
  alvo("ver-tudo").setAttribute("aria-current", String(noTudo));
  alvo("ver-mudou").setAttribute("aria-current", String(!noTudo && !["fim", "chegou"].includes(onde)));
  if (!noTudo && !["fim", "chegou"].includes(onde)) lembrar(onde);
  marcar();
  const cena = document.getElementById("cena-" + onde.slice(5));
  if (cena) cena.scrollIntoView(); else scrollTo(0, 0);
}

function lembrado() {
  try { return localStorage.getItem(LUGAR); } catch { return ""; }
}

function pintarSalvo({ quantas, falhou }) {
  const temAlgo = vivas().length || Object.keys(estado.respostas).length;
  alvo("salvo").classList.toggle("ruim", Boolean(falhou));
  alvo("salvo").textContent = falhou ? "NÃO enviada: " + falhou + ". Está guardada aqui e tento de novo." : quantas ? "Enviando" : temAlgo ? "Tudo salvo" : "";
}

function setas(e) {
  if (e.target.closest("textarea, input, select") || !alvo("nota").hidden || e.ctrlKey || e.altKey || e.metaKey) return;
  const passo = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  const i = passos.findIndex((p) => p.id === onde);
  if (passo && i >= 0 && passos[i + passo]) ir(passos[i + passo].id);
}

aoMudar(pintarSalvo);
await comecar();
pintarSalvo(situacao());
montar({ onde: () => onde, versao: dados.versao });
addEventListener("hashchange", () => { fechar(); desenhar(); });
addEventListener("keydown", setas);
alvo("ver-mudou").addEventListener("click", () => ir(passos[passoDe(lembrado())].id));
alvo("ver-tudo").addEventListener("click", () => ir("tudo"));
alvo("encerrar").addEventListener("click", () => ir("fim"));
if (!location.hash && lembrado()) history.replaceState(null, "", "#" + lembrado());
desenhar();
globalThis.Conversa?.montar({ assunto: () => "Roteiro v3: " + (alvo("tela").querySelector("h1")?.textContent || "") });

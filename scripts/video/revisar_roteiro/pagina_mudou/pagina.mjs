import { abrir, fechar, marcar, montar, semImagem } from "./anotar.mjs";
import { aoMudar, comecar, enviar, estado, mexer, situacao, vivas } from "./guardar.mjs";
import { soltar, vigiar } from "./teclado.mjs";
import { anota, botao, cartao, el, partes, rico } from "./pecas.mjs";

const LUGAR = "roteiro-v3-continua";
const alvo = (id) => globalThis.document.getElementById(id);
const dados = await (await fetch("/dados.json", { cache: "no-store" })).json();
const cenas = new Map(dados.cenas.map((c) => [c.id, c]));
const comNota = dados.cenas.filter((c) => dados.cartoes.some((k) => k.cena === c.id));
const faltam = dados.cenas.slice(dados.cenas.indexOf(comNota.at(-1)) + 1);
const respondida = (p) => Boolean(estado.respostas[p.id]?.opcao || estado.respostas[p.id]?.texto);
const continuar = faltam.map((c) => ({ tipo: "falta", id: c.id, c }));
let mudou = [];
let onde = "";
let mandando = false;
let erro = null;

function separar() {
  const perguntas = dados.perguntas.filter((p) => !respondida(p));
  mudou = [...perguntas.map((p) => ({ tipo: "pergunta", id: p.id, p })), ...comNota.map((c) => ({ tipo: "cena", id: c.id, c })), { tipo: "alem", id: "alem" }];
}

const pedida = () => globalThis.location.hash.slice(1).replace(/^cena-/, "");
const inicio = () => (faltam.length ? continuar : mudou)[0].id;
const listaDe = (nome) => [continuar, mudou].find((l) => l.some((p) => p.id === nome)) || [];

function lembrar(nome) {
  try { localStorage.setItem(LUGAR, nome); } catch { onde = nome; }
}

function ir(nome) {
  fechar();
  if (globalThis.location.hash === "#" + nome) desenhar();
  else globalThis.location.hash = nome;
}

function andar(passos, i) {
  const e = el("div", "andar livre");
  if (i > 0) e.append(botao("Voltar", "", () => ir(passos[i - 1].id)));
  const depois = passos[i + 1];
  const rotulo = { falta: "Próxima cena", cena: "Próxima cena", pergunta: "Próxima", alem: "O que mais mudou" };
  e.append(depois ? botao(rotulo[depois.tipo], "forte", () => ir(depois.id)) : botao("Terminei: encerrar", "forte", () => ir("fim")));
  return e;
}

function responder(p, novo) {
  const antes = estado.respostas[p.id] || {};
  mexer("respostas", p.id, { pergunta: p.pergunta, opcao: antes.opcao || "", texto: antes.texto || "", versao: dados.versao, ...novo });
}

function opcoes(p, seguir) {
  const dada = estado.respostas[p.id]?.opcao;
  return el("div", "opcoes", ...p.opcoes.map((o) => {
    const classe = o.nome === dada ? " escolhida" : o.recomendada && !dada ? " recomendada" : "";
    const b = botao(o.nome, "opcao" + classe, () => {
      responder(p, { opcao: o.nome === dada ? "" : o.nome });
      if (o.nome === dada) desenhar(); else seguir();
    });
    const dica = [o.nome === dada && "Sua resposta. Toque para tirar", o.recomendada && o.nome !== dada && "Recomendada"].filter(Boolean)[0];
    if (dica) b.append(el("small", "", dica));
    return anota(b, "pergunta-" + p.id + "/" + o.nome);
  }));
}

function telaPergunta({ p }, passos, i) {
  const seguir = () => ir(passos[i + 1].id);
  const campo = el("textarea");
  campo.rows = 2;
  campo.maxLength = 5000;
  campo.value = estado.respostas[p.id]?.texto || "";
  campo.addEventListener("input", () => responder(p, { texto: campo.value }));
  const pular = botao(estado.respostas[p.id]?.opcao || campo.value ? "Seguir" : "Deixar em branco", "", seguir);
  campo.addEventListener("input", () => { pular.textContent = "Seguir"; });
  const escrever = el("div", "escrever livre", el("label", "", "Ou diga do seu jeito", campo),
    el("div", "andar", ...(i ? [botao("Voltar", "", () => ir(passos[i - 1].id))] : []), pular));
  escrever.dataset.escrever = "1";
  return [
    el("p", "passo", "Pergunta " + (i + 1) + " de " + passos.filter((x) => x.tipo === "pergunta").length),
    anota(el("h1", "", p.pergunta), "pergunta-" + p.id),
    el("div", "mostra", ...p.mostra.map((m, n) => anota(el("div", "quadro", el("span", "", m.rotulo), el("b", "", m.texto)), "pergunta-" + p.id + "/quadro-" + n))),
    el("p", "", p.motivo),
    opcoes(p, seguir),
    escrever,
  ];
}

function escolherCena(cenasDaLista, atual) {
  const s = el("select", "livre");
  s.setAttribute("aria-label", "Ir para outra cena");
  cenasDaLista.forEach((c, n) => s.add(new globalThis.Option(n + 1 + ". " + c.pt, c.id, false, c.id === atual)));
  s.addEventListener("change", () => ir(s.value));
  return s;
}

function falada(p) {
  const r = estado.respostas[p.id] || {};
  return [r.opcao, r.texto].filter(Boolean).join(". ");
}

function respondidas() {
  const feitas = dados.perguntas.filter(respondida);
  if (!feitas.length) return [];
  const linha = (p) => el("div", "quadro", el("span", "", p.pergunta), el("b", "", falada(p)));
  return [el("details", "feitas livre", el("summary", "", feitas.length + (feitas.length > 1 ? " perguntas respondidas" : " pergunta respondida")), ...feitas.map(linha))];
}

function telaFalta({ c }, passos, i) {
  return [
    el("p", "passo", "Cena " + (i + 1) + " de " + passos.length),
    ...(i ? [] : [el("p", "continua", "Faltam " + passos.length + " cenas: continue de onde parou"), el("p", "", "Ligue Anotar e toque no que não gostar. O que ficar sem nota segue como está.")]),
    escolherCena(faltam, c.id),
    anota(el("div", "", el("h1", "", c.pt), el("p", "pt", c.en)), c.id),
    ...partes(c, null, false),
    andar(passos, i),
  ];
}

function telaCena({ c }, passos, i) {
  const n = comNota.indexOf(c);
  return [
    el("p", "passo", "Cena " + (n + 1) + " de " + comNota.length + " com nota sua"),
    escolherCena(comNota, c.id),
    anota(el("div", "", el("h1", "", c.pt), el("p", "pt", c.en)), c.id),
    ...(n ? [] : [...respondidas(), el("p", "", "Só anote o que não gostar. O que ficar sem nota segue como está.")]),
    ...dados.cartoes.filter((k) => k.cena === c.id).map((k) => cartao(k, cenas)),
    andar(passos, i),
  ];
}

function telaAlem(_, passos, i) {
  const lista = el("ul", "alem", ...dados.alem.map((a, n) => anota(el("li", a.nivel === 2 ? "dentro" : "", ...rico(a.texto)), "alem-" + n)));
  const outras = dados.sem_nota.map((id) => botao(cenas.get(id).pt, "", () => ir("tudo/" + id)));
  return [el("h1", "", "O que mudou além das suas notas"), lista, el("h2", "", "Cenas que mudaram sem nota sua"), el("div", "opcoes livre", ...outras), andar(passos, i)];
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
  const linhas = dados.perguntas.map((p) => el("div", "quadro", el("span", "", (respondida(p) ? "Respondida: " : "Em branco: ") + p.pergunta)));
  const n = vivas().length;
  return [...linhas, el("div", "quadro", el("span", "", "Notas novas"), el("b", "", n ? String(n) : "Nenhuma"))];
}

async function encerrar(semEsperar) {
  if (mandando) return;
  fechar();
  erro = null;
  const fotos = semEsperar ? [] : semImagem();
  if (fotos.length) { naoFoi({ texto: "NÃO encerrou: falta imagem em nota sua.", fotos }); return; }
  mandando = true;
  desenhar();
  const foi = await enviar("/api/encerrar") && !situacao().quantas;
  mandando = false;
  if (foi) { pintarSalvo(situacao()); ir("chegou"); }
  else naoFoi({ texto: "NÃO encerrou: " + (situacao().motivo || "ainda falta uma nota") + ". Está guardada aqui. Toque de novo.", fotos: [] });
}

function naoFoi(motivo) {
  erro = motivo;
  pintarSalvo(situacao());
  if (onde === "fim") desenhar();
}

function avisoDoFim() {
  if (!erro) return [];
  const aviso = el("p", "ruim", erro.texto);
  aviso.setAttribute("role", "alert");
  const linhas = erro.fotos.map((f) => el("div", "quadro livre", el("p", "", "Nota " + f.n + ": a imagem " + f.motivo + "."),
    botao("Abrir a nota " + f.n, "", () => abrir(f.id, estado.notas[f.id]))));
  return [aviso, ...linhas];
}

function telaFim() {
  const b = botao(mandando ? "Enviando" : "Encerrar e enviar", "opcao forte", () => encerrar(false));
  b.disabled = mandando;
  const sem = erro?.fotos.length ? [botao("Encerrar sem a imagem", "", () => encerrar(true))] : [];
  return [el("h1", "", "Encerrar a revisão?"), ...avisoDoFim(), el("div", "opcoes livre", b, ...sem, botao("Voltar para as cenas", "", () => ir(inicio()))), ...resumo()];
}

function telaChegou() {
  return [el("div", "chegou livre", el("h1", "", "Pronto, chegou!"), el("p", "", "Suas respostas e notas estão guardadas. O chief recebe o aviso. Pode fechar."),
    botao("Quero mudar algo", "", () => ir(inicio())))];
}

function conteudo(nome) {
  if (nome.startsWith("tudo")) return telaTudo();
  if (nome === "fim") return telaFim();
  if (nome === "chegou") return telaChegou();
  const passos = listaDe(nome);
  const i = passos.findIndex((p) => p.id === nome);
  return { falta: telaFalta, pergunta: telaPergunta, cena: telaCena, alem: telaAlem }[passos[i].tipo](passos[i], passos, i);
}

function desenhar() {
  const nome = pedida();
  onde = /^(tudo.*|fim|chegou)$/.test(nome) || listaDe(nome).length ? nome : inicio();
  soltar();
  alvo("tela").replaceChildren(...conteudo(onde));
  const lista = listaDe(onde);
  const atual = { "ver-falta": lista === continuar, "ver-mudou": lista === mudou, "ver-tudo": onde.startsWith("tudo") };
  for (const [id, sim] of Object.entries(atual)) alvo(id).setAttribute("aria-current", String(sim));
  if (atual["ver-falta"]) lembrar(onde);
  marcar();
  const cena = globalThis.document.getElementById("cena-" + onde.slice(5));
  if (cena) cena.scrollIntoView(); else globalThis.scrollTo(0, 0);
}

function lembrado() {
  try { return localStorage.getItem(LUGAR); } catch { return ""; }
}

const primeira = () => (continuar.some((p) => p.id === lembrado()) ? lembrado() : inicio());

function pintarSalvo({ quantas, falhou }) {
  const temAlgo = vivas().length || Object.keys(estado.respostas).length;
  const ruim = falhou || erro;
  alvo("salvo").classList.toggle("ruim", Boolean(ruim));
  alvo("salvo").textContent = !falhou && erro ? "NÃO encerrou" : falhou ? "NÃO enviada: " + falhou + ". Está guardada aqui e tento de novo." : quantas ? "Enviando" : temAlgo ? "Tudo salvo" : "";
}

const comTecla = (e) => e.ctrlKey || e.altKey || e.metaKey;

function setas(e) {
  if (e.target.closest("textarea, input, select") || !alvo("nota").hidden || comTecla(e)) return;
  const passo = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  const passos = listaDe(onde);
  const i = passos.findIndex((p) => p.id === onde);
  if (passo && i >= 0 && passos[i + passo]) ir(passos[i + passo].id);
}

vigiar();
aoMudar(pintarSalvo);
await comecar();
separar();
pintarSalvo(situacao());
montar({ onde: () => onde, versao: dados.versao });
globalThis.addEventListener("hashchange", () => { fechar(); desenhar(); });
globalThis.addEventListener("keydown", setas);
alvo("ver-mudou").addEventListener("click", () => ir(mudou[0].id));
alvo("ver-tudo").addEventListener("click", () => ir("tudo"));
alvo("encerrar").addEventListener("click", () => ir("fim"));
alvo("ver-falta").addEventListener("click", () => ir(primeira()));
alvo("ver-falta").hidden = !faltam.length;
alvo("ver-falta").textContent = "Faltam " + faltam.length + " cenas";
if (!cenas.has(pedida())) globalThis.history.replaceState(null, "", "#" + primeira());
desenhar();
globalThis.Conversa?.montar({ assunto: () => "Roteiro v3: " + (alvo("tela").querySelector("h1")?.textContent || "") });

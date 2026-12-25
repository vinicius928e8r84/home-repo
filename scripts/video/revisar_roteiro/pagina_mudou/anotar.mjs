import { comFotos, faltaAqui, motivo, mudouNota, olhar, vazia } from "./fotos.mjs";
import { estado, mexer, vivas } from "./guardar.mjs";

const LIGADO = "roteiro-v3-anotando";
const alvo = (id) => globalThis.document.getElementById(id);
const raiz = globalThis.document.documentElement;
let aberta = null;
let gancho = {};

const ligado = () => raiz.classList.contains("anotando");
const chaveDasFotos = (id) => "roteiro-v3-" + id;
const novoId = () => [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("");
const AQUI = esteAparelho();
const vigias = new Map();

function esteAparelho() {
  const nome = "roteiro-v3-aparelho";
  try {
    const meu = localStorage.getItem(nome) || novoId();
    localStorage.setItem(nome, meu);
    return meu;
  } catch { return novoId(); }
}

export function pintarBotao() {
  const n = vivas().length;
  alvo("anotar").textContent = (ligado() ? "Anotando" : "Anotar") + (n ? " · " + n : "");
  alvo("anotar").setAttribute("aria-pressed", String(ligado()));
}

function mudarModo(sim) {
  raiz.classList.toggle("anotando", sim);
  try { localStorage.setItem(LIGADO, sim ? "1" : ""); } catch { raiz.dataset.semMemoria = "1"; }
  if (!sim) fechar();
  pintarBotao();
}

function marca(id, n) {
  const b = globalThis.document.createElement("button");
  b.type = "button";
  b.className = "marca livre";
  b.textContent = n;
  b.setAttribute("aria-label", "Abrir a nota " + n);
  b.addEventListener("click", (e) => { e.stopPropagation(); abrir(id, estado.notas[id]); });
  return b;
}

export function marcar() {
  globalThis.document.querySelectorAll(".marca").forEach((m) => m.remove());
  const lugares = new Map([...globalThis.document.querySelectorAll("[data-anota]")].map((e) => [e.dataset.anota, e]));
  vivas().forEach(([id, nota], i) => lugares.get(nota.alvo)?.append(marca(id, i + 1)));
  pintarBotao();
}

function guardarAberta(texto) {
  const nota = { ...comFotos(aberta, AQUI), texto };
  nota.apagada = vazia(nota);
  aberta.nota = nota;
  alvo("nota-apagar").textContent = nota.apagada ? "Cancelar" : "Apagar";
  const antes = estado.notas[aberta.id];
  if (antes ? mudouNota(nota, antes) : !nota.apagada) mexer("notas", aberta.id, nota);
}

const guardarTexto = () => guardarAberta(alvo("nota-texto").value);

function subirDepois(id) {
  if (vigias.has(id) || !globalThis.Anexo) return;
  const casa = globalThis.document.createElement("div");
  const esta = { casa, fotos: null, pronta: true, vistas: new Set(), viu: false };
  const conferir = () => {
    if (!esta.fotos || vigias.get(id) !== esta) return;
    olhar(esta);
    esta.nota = estado.notas[id];
    if (esta.nota.apagada) { pararDeSubir(id); return; }
    const nova = comFotos(esta, AQUI);
    if (mudouNota(nova, esta.nota)) mexer("notas", id, nova);
    if (!faltaAqui(nova, AQUI)) pararDeSubir(id);
  };
  vigias.set(id, esta);
  esta.fotos = globalThis.Anexo.montar({ campo: globalThis.document.createElement("textarea"), onde: casa, solta: casa, chave: chaveDasFotos(id), mudou: conferir });
  conferir();
}

function pararDeSubir(id) {
  vigias.get(id)?.fotos.soltar();
  vigias.delete(id);
}

export function semImagem() {
  return vivas().flatMap(([id, nota], i) => {
    if (!nota.faltaImagem) return [];
    const casa = vigias.get(id)?.casa;
    const recusa = casa?.querySelector(".ax-recusada figcaption")?.textContent;
    return [{ id, n: i + 1, motivo: motivo(nota, AQUI, { recusa, temAlgo: Boolean(casa?.querySelector(".ax-mini")) }) }];
  });
}

function esconder() {
  aberta.fotos?.soltar();
  aberta = null;
  alvo("nota").hidden = true;
  alvo("nota-texto").blur();
}

export function fechar() {
  if (!aberta) return;
  guardarAberta(alvo("nota-texto").value.trim());
  const { id, nota } = aberta;
  esconder();
  if (!nota.apagada && faltaAqui(nota, AQUI)) subirDepois(id);
  marcar();
}

async function montarFotos(esta) {
  if (!globalThis.Anexo) return;
  const conferir = () => {
    if (!esta.fotos || !esta.pronta || aberta !== esta) return;
    olhar(esta);
    guardarTexto();
  };
  esta.fotos = globalThis.Anexo.montar({ campo: alvo("nota-texto"), onde: alvo("nota-fotos"), solta: alvo("nota"), chave: chaveDasFotos(esta.id), mudou: conferir });
  if (!faltaAqui(esta.nota, AQUI)) await esta.fotos.carregar(esta.nota.imagens || []);
  esta.pronta = true;
  conferir();
}

export function abrir(id, nota) {
  fechar();
  pararDeSubir(id);
  aberta = { id, nota, fotos: null, pronta: false, vistas: new Set(), viu: false };
  alvo("nota-onde").textContent = "Nota em: " + (nota.trecho || "esta tela");
  alvo("nota-texto").value = nota.texto || "";
  alvo("nota-apagar").textContent = nota.em ? "Apagar" : "Cancelar";
  alvo("nota").hidden = false;
  montarFotos(aberta);
  alvo("nota-texto").focus({ preventScroll: true });
  acompanhar();
}

function apagar() {
  const { id, nota } = aberta;
  esconder();
  if (estado.notas[id]) mexer("notas", id, { ...nota, texto: alvo("nota-texto").value, faltaImagem: false, faltaEm: [], apagada: true });
  marcar();
}

const largo = () => globalThis.innerWidth >= 1000;

function acompanhar() {
  const v = globalThis.visualViewport;
  if (aberta && v) alvo("nota").style.top = largo() ? "" : v.offsetTop + 8 + "px";
}

function mostrarLugar(lugar) {
  const { top, bottom } = lugar.getBoundingClientRect();
  const nota = alvo("nota").getBoundingClientRect();
  if (!largo()) globalThis.scrollBy(0, top - nota.bottom - 12);
  else if (bottom > nota.top) globalThis.scrollBy(0, Math.min(top - 90, bottom - nota.top + 12));
}

function textoDe(lugar) {
  const copia = lugar.cloneNode(true);
  copia.querySelectorAll(".marca").forEach((m) => m.remove());
  copia.querySelectorAll("p, h1, h2, small, b, span").forEach((e) => e.append(" "));
  return copia.textContent.replace(/\s+/g, " ").trim().slice(0, 300);
}

function tocar(e) {
  if (!ligado() || e.target.closest(".livre, .cv-casa")) return;
  e.preventDefault();
  e.stopPropagation();
  const lugar = e.target.closest("[data-anota]") || alvo("tela");
  const escolhido = String(globalThis.getSelection()).trim().slice(0, 300);
  fechar();
  const deTela = lugar === alvo("tela");
  abrir(novoId(), { nasceu: Date.now(), alvo: deTela ? gancho.onde() : lugar.dataset.anota, trecho: escolhido || (deTela ? "" : textoDe(lugar)), cena: gancho.onde(), versao: gancho.versao });
  if (!deTela) mostrarLugar(lugar);
}

function tecla(e) {
  if (e.key === "Escape") { if (aberta) fechar(); else mudarModo(false); return; }
  if (e.key.toLowerCase() === "a" && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest("textarea, input, select")) { e.preventDefault(); mudarModo(!ligado()); }
}

export function montar(opcoes) {
  gancho = opcoes;
  globalThis.document.addEventListener("click", tocar, true);
  globalThis.document.addEventListener("keydown", tecla);
  alvo("anotar").addEventListener("click", () => mudarModo(!ligado()));
  alvo("nota-pronto").addEventListener("click", fechar);
  alvo("nota-apagar").addEventListener("click", apagar);
  alvo("nota-texto").addEventListener("input", guardarTexto);
  globalThis.visualViewport?.addEventListener("resize", acompanhar);
  globalThis.visualViewport?.addEventListener("scroll", acompanhar);
  let antes = "";
  try { antes = localStorage.getItem(LIGADO); } catch { antes = ""; }
  mudarModo(Boolean(antes));
  for (const [id, n] of vivas()) if (faltaAqui(n, AQUI)) subirDepois(id);
}

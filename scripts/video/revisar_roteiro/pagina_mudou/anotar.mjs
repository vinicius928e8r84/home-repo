import { estado, mexer, vivas } from "./guardar.mjs";

const LIGADO = "roteiro-v3-anotando";
const alvo = (id) => globalThis.document.getElementById(id);
const raiz = globalThis.document.documentElement;
let aberta = null;
let gancho = {};

const ligado = () => raiz.classList.contains("anotando");
const chaveDasFotos = (id) => "roteiro-v3-" + id;
const novoId = () => [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("");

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

function guardarTexto() {
  const { id, nota } = aberta;
  aberta.nota = { ...nota, texto: alvo("nota-texto").value };
  mexer("notas", id, aberta.nota);
}

function vigiarFotos(id) {
  globalThis.Anexo.enviar(chaveDasFotos(id)).then((ids) => {
    const nota = estado.notas[id];
    if (nota && !nota.apagada && aberta?.id !== id) mexer("notas", id, { ...nota, imagens: ids, faltaImagem: false });
  }, () => setTimeout(() => { if (estado.notas[id]?.faltaImagem) vigiarFotos(id); }, 5000));
}

function comFotos({ nota, fotos, pronta }) {
  if (!fotos || !pronta) return nota;
  return { ...nota, imagens: fotos.ids(), faltaImagem: fotos.pendentes() > 0 };
}

const mudouNota = (a, b) => ["texto", "faltaImagem", "apagada"].some((c) => (a[c] || "") !== (b[c] || "")) || String(a.imagens || "") !== String(b.imagens || "");

const vazia = (nota) => !nota.texto && !nota.imagens?.length && !nota.faltaImagem;
const valeGuardar = (nota, antes) => (antes ? mudouNota(nota, antes) : !nota.apagada);

function esconder() {
  aberta.fotos?.soltar();
  aberta = null;
  alvo("nota").hidden = true;
  alvo("nota-texto").blur();
}

export function fechar() {
  if (!aberta) return;
  const id = aberta.id;
  const nota = { ...comFotos(aberta), texto: alvo("nota-texto").value.trim() };
  if (vazia(nota)) nota.apagada = true;
  esconder();
  if (valeGuardar(nota, estado.notas[id])) mexer("notas", id, nota);
  if (nota.faltaImagem) vigiarFotos(id);
  marcar();
}

async function montarFotos(esta) {
  if (!globalThis.Anexo) return;
  esta.fotos = globalThis.Anexo.montar({ campo: alvo("nota-texto"), onde: alvo("nota-fotos"), solta: alvo("nota"), chave: chaveDasFotos(esta.id) });
  if (!esta.nota.faltaImagem) await esta.fotos.carregar(esta.nota.imagens || []);
  esta.pronta = true;
}

function abrir(id, nota) {
  fechar();
  aberta = { id, nota, fotos: null, pronta: false };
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
  if (estado.notas[id]) mexer("notas", id, { ...nota, texto: alvo("nota-texto").value, faltaImagem: false, apagada: true });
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
  for (const [id, n] of vivas()) if (n.faltaImagem && globalThis.Anexo) vigiarFotos(id);
}

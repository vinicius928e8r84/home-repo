const CHAVE = "roteiro-v3-estado";
const VOLTA_MS = 4000;
const GRUPOS = ["notas", "respostas"];
const ouvintes = new Set();
let indo = null;
let falhou = "";
let relogio = 0;

function doAparelho() {
  try { return JSON.parse(localStorage.getItem(CHAVE)) || {}; } catch { return {}; }
}

export const estado = { notas: {}, respostas: {}, faltam: {}, ...doAparelho() };

function noAparelho() {
  try { localStorage.setItem(CHAVE, JSON.stringify(estado)); } catch { falhou ||= "Este aparelho não está guardando cópia."; }
}

function contar() { for (const f of ouvintes) f(situacao()); }

export const aoMudar = (f) => { ouvintes.add(f); };

export function situacao() {
  const quantas = Object.keys(estado.faltam).length;
  return { quantas, falhou: quantas ? falhou : "", motivo: falhou };
}

function receber(veio) {
  for (const g of GRUPOS) {
    for (const [nome, item] of Object.entries(veio[g] || {})) {
      if (item.em > (estado[g][nome]?.em || 0)) estado[g][nome] = item;
    }
  }
}

function pacote() {
  const vai = { notas: {}, respostas: {} };
  for (const lugar of Object.keys(estado.faltam)) {
    const corte = lugar.indexOf("/");
    const [g, nome] = [lugar.slice(0, corte), lugar.slice(corte + 1)];
    vai[g][nome] = estado[g][nome];
  }
  return vai;
}

async function pedir(caminho, corpo) {
  const r = await fetch(caminho, { method: corpo ? "POST" : "GET", cache: "no-store", signal: AbortSignal.timeout(15000), ...(corpo && { headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) }) });
  const veio = await r.json().catch(() => ({}));
  if (!r.ok || !veio.ok) throw new Error(veio.erro || "o servidor não guardou");
  return veio;
}

function confirmar(foi, veio) {
  for (const g of GRUPOS) {
    for (const [nome, item] of Object.entries(foi[g])) {
      const guardado = veio[g]?.[nome]?.em >= item.em;
      if (guardado && estado[g][nome].em === item.em) delete estado.faltam[g + "/" + nome];
    }
  }
  receber(veio);
}

async function levar(caminho) {
  const foi = pacote();
  try {
    confirmar(foi, await pedir(caminho, foi));
    falhou = "";
    return true;
  } catch (e) {
    falhou = e instanceof TypeError || e.name === "TimeoutError" ? "sem conexão" : e.message;
    return false;
  } finally {
    noAparelho();
    contar();
  }
}

export async function enviar(caminho = "/api/estado") {
  while (indo) await indo;
  if (caminho === "/api/estado" && !Object.keys(estado.faltam).length) return true;
  indo = levar(caminho).finally(() => { indo = null; });
  return indo;
}

export function mexer(grupo, nome, item) {
  const em = Math.max(Date.now(), (estado[grupo][nome]?.em || 0) + 1);
  estado[grupo][nome] = { ...item, em };
  estado.faltam[grupo + "/" + nome] = 1;
  noAparelho();
  contar();
  clearTimeout(relogio);
  relogio = setTimeout(enviar, 600);
}

export async function comecar() {
  try { receber(await pedir("/api/estado")); noAparelho(); } catch (e) { falhou = e.message; }
  setInterval(() => { if (!indo) enviar(); }, VOLTA_MS);
  globalThis.addEventListener("online", () => enviar());
  enviar();
}

export const vivas = () => Object.entries(estado.notas).filter(([, n]) => !n.apagada).sort((a, b) => a[1].nasceu - b[1].nasceu);

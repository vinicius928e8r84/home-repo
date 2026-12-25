const SAIDA =
  "Aprovar execução, mexer em ambiente e disparar a fábrica é clique de gente, no GitHub, pelo dono. " +
  "Isto é cinto, não cadeado: segura quem não quer burlar, não quem quer. " +
  "Reexecutar, cancelar e acompanhar checks (`gh run rerun`, `cancel`, `watch`) continuam liberados.";

const ESCRITA_GH = /^(?:-[A-Za-z]*[fF]|--(?:field|raw-field|input))/;
const ESCRITA_CURL = /^(?:-[A-Za-z]*[dFT]|--(?:data[\w-]*|json|form|upload-file))/;
const COM_VALOR = new Set(["-R", "--repo", "--ref", "-r", "-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache", "--json", "-p", "--preview", "-X", "--method", "--request", "-f", "-F", "--field", "--raw-field", "--input", "-d", "--data"]);
const EMBRULHOS = new Set(["sudo", "env", "command", "time", "nohup", "setsid", "exec", "xargs", "do", "then", "else", "if", "while", "until", "elif", "!", "{", "(", "timeout", "nice"]);
const APROVA = /(?:^|\/)actions\/runs\/[^/]*\/approve$/i;
const ESTRUTURA = /(?:^|\/)(?:pending_deployments|environments|deployments)(?:\/|$)/;
const DISPARO_DE_WORKFLOW = /(?:^|\/)actions\/workflows\/([^/]+)\/dispatches$/;
const DISPARO_GERAL = /(?:^|\/)dispatches$/;

const limpo = (texto: string) => texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function fechamento(texto: string, de: number): number {
  let nivel = 1;
  for (let i = de; i < texto.length; i++) {
    if (texto[i] === "(") nivel++;
    if (texto[i] === ")" && --nivel === 0) return i;
  }
  return texto.length;
}

type Estado = { comandos: string[][]; atual: string[]; palavra: string; tem: boolean; aspa: string };

function fecha(e: Estado) {
  if (e.tem) e.atual.push(e.palavra);
  e.palavra = "";
  e.tem = false;
}

function encerra(e: Estado) {
  fecha(e);
  if (e.atual.length) e.comandos.push(e.atual);
  e.atual = [];
}

function substitui(e: Estado, texto: string, i: number): number {
  const fim = fechamento(texto, i + 2);
  e.comandos.push(...partir(texto.slice(i + 2, fim)));
  e.palavra += "X";
  return fim;
}

function dentroDeAspas(e: Estado, texto: string, i: number): number {
  const c = texto[i];
  if (c === "$" && e.aspa === '"' && texto[i + 1] === "(") return substitui(e, texto, i);
  if (c === e.aspa) { e.aspa = ""; return i; }
  if (c === "\\" && e.aspa === '"' && i + 1 < texto.length) { e.palavra += texto[i + 1]; return i + 1; }
  e.palavra += c;
  return i;
}

function caractere(e: Estado, c: string) {
  if (/[;&|\n`()]/.test(c)) encerra(e);
  else if (/\s/.test(c)) fecha(e);
  else { e.palavra += c; e.tem = true; }
}

function foraDeAspas(e: Estado, texto: string, i: number): number {
  const c = texto[i];
  if (c === "$" && texto[i + 1] === "(") {
    e.tem = true;
    return substitui(e, texto, i);
  }
  if (c === "'" || c === '"') { e.aspa = c; e.tem = true; return i; }
  if (c === "\\" && i + 1 < texto.length) { e.palavra += texto[i + 1]; e.tem = true; return i + 1; }
  caractere(e, c);
  return i;
}

function partir(comando: string): string[][] {
  const e: Estado = { comandos: [], atual: [], palavra: "", tem: false, aspa: "" };
  const texto = comando.replace(/\\\r?\n/g, "");
  for (let i = 0; i < texto.length; i++) i = e.aspa ? dentroDeAspas(e, texto, i) : foraDeAspas(e, texto, i);
  encerra(e);
  return e.comandos;
}

function programa(palavras: string[]): string[] {
  let i = 0;
  let embrulhado = false;
  while (i < palavras.length) {
    const p = palavras[i];
    if (EMBRULHOS.has(p)) embrulhado = true;
    else if (!(/^\w+=/.test(p) || (embrulhado && (p.startsWith("-") || /^\d/.test(p))))) break;
    i++;
  }
  return palavras.slice(i);
}

function semFlags(palavras: string[]): string[] {
  const sobra: string[] = [];
  for (let i = 0; i < palavras.length; i++) {
    const p = palavras[i];
    if (COM_VALOR.has(p)) i++;
    else if (!p.startsWith("-")) sobra.push(p);
  }
  return sobra;
}

function metodoNaPalavra(palavras: string[], i: number): string | null {
  const p = palavras[i];
  const colado = p.match(/^-[A-Za-z]*X(.+)$/) ?? p.match(/^--(?:method|request)=(.+)$/);
  if (colado) return colado[1].toUpperCase();
  if (/^-[A-Za-z]*X$/.test(p) || p === "--method" || p === "--request") return (palavras[i + 1] ?? "").toUpperCase();
  return null;
}

function metodoDe(palavras: string[], escrita: RegExp): string {
  for (let i = 0; i < palavras.length; i++) {
    const achado = metodoNaPalavra(palavras, i);
    if (achado !== null) return achado;
  }
  return palavras.some((p) => escrita.test(p)) ? "POST" : "GET";
}

function caminhoDe(alvo: string): string {
  return alvo.replace(/^https?:\/\/[^/]+\//, "").replace(/\?.*$/, "").replace(/\/+$/, "");
}

function pelaApi(caminho: string, metodo: string): string | null {
  if (APROVA.test(caminho)) return "aprovar execução de workflow";
  if (metodo === "GET" || /\/contents\//.test(caminho)) return null;
  const workflow = caminho.match(DISPARO_DE_WORKFLOW);
  if (workflow) return /fabrica|agente|^\d+$/.test(limpo(workflow[1])) ? "disparar o workflow da fábrica" : null;
  if (ESTRUTURA.test(caminho) || DISPARO_GERAL.test(caminho)) return "mudar ambiente, deployment, aprovação ou disparar workflow pela API";
  return null;
}

function julgaWorkflowRun(palavras: string[], nomeBruto: string): string | null {
  const nome = limpo(nomeBruto);
  if (!palavras.some((p) => p === "--help" || p === "-h") && (!nome || /fabrica|agente|^\d+$/.test(nome))) return "disparar o workflow da fábrica";
  return null;
}

function julgaGraphql(palavras: string[]): string | null {
  return /mutation\s*\{?\s*(?:\w+:\s*)?(?:approveDeployments|createEnvironment|deleteEnvironment|createDeployment|createDeploymentStatus)/i.test(palavras.join(" ")) ? "mudar ambiente ou aprovar deployment pelo GraphQL" : null;
}

function julgaGh(palavras: string[]): string | null {
  const alvos = semFlags(palavras.slice(1));
  if (alvos[0] === "workflow" && alvos[1] === "run") return julgaWorkflowRun(palavras, alvos[2] ?? "");
  if (alvos[0] !== "api") return null;
  const caminho = caminhoDe(alvos[1] ?? "");
  if (caminho === "graphql") return julgaGraphql(palavras);
  return pelaApi(caminho, metodoDe(palavras, ESCRITA_GH));
}

function julgaCurl(palavras: string[]): string | null {
  const metodo = metodoDe(palavras, ESCRITA_CURL);
  for (const alvo of palavras.filter((p) => /api\.github\.com|^\$|^\/?repos\//.test(p))) {
    const motivo = pelaApi(caminhoDe(alvo), metodo);
    if (motivo) return motivo;
  }
  return null;
}

function dentroDoEmbrulho(palavras: string[], nome: string | undefined): string | null {
  if ((nome === "bash" || nome === "sh") && palavras.some((p) => /^-\w*c$/.test(p))) {
    return motivoDaAprovacao(palavras[palavras.findIndex((p) => /^-\w*c$/.test(p)) + 1] ?? "");
  }
  if (nome === "eval") return motivoDaAprovacao(palavras.slice(1).join(" "));
  return null;
}

function doPrograma(palavras: string[], nome: string | undefined): string | null {
  if (nome === "gh") return julgaGh(palavras);
  return nome === "curl" ? julgaCurl(palavras) : null;
}

export function motivoDaAprovacao(comando: string): string | null {
  for (const bruto of partir(comando)) {
    const palavras = programa(bruto);
    const nome = (palavras[0] ?? "").split("/").pop();
    const motivo = dentroDoEmbrulho(palavras, nome) ?? doPrograma(palavras, nome);
    if (motivo) return motivo;
  }
  return null;
}

export default function (pi: any) {
  pi.on("tool_call", async (event: any) => {
    if (event.toolName !== "bash") return;
    const motivo = motivoDaAprovacao(String(event.input?.command ?? ""));
    if (motivo) return { block: true, reason: `Bloqueado: ${motivo}. ${SAIDA}` };
  });
}

const SAIDA =
  "Aprovar execução, mexer em ambiente e disparar a fábrica é clique de gente, no GitHub, pelo dono. " +
  "Isto é cinto, não cadeado: segura quem não quer burlar, não quem quer. " +
  "Reexecutar, cancelar e acompanhar checks (`gh run rerun`, `cancel`, `watch`) continuam liberados.";

const FAZ_ESCRITA = /^(?:-[A-Za-z]*[fFdT]|--(?:field|raw-field|input|data[\w-]*|json|form|upload-file))/;
const COM_VALOR = new Set(["-R", "--repo", "--ref", "-r", "-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache", "--json", "-p", "--preview", "-X", "--method", "--request", "-f", "-F", "--field", "--raw-field", "--input", "-d", "--data"]);
const EMBRULHOS = new Set(["sudo", "env", "command", "time", "nohup", "setsid", "exec", "xargs", "do", "then", "else", "!", "{", "(", "timeout", "nice"]);
const ESTRUTURA = /^(?:actions\/runs\/[^/]*\/approve|(?:.*\/)?pending_deployments|(?:.*\/)?environments(?:\/.*)?|(?:.*\/)?deployments(?:\/.*)?|(?:.*\/)?dispatches|actions\/workflows\/[^/]*\/dispatches)$/;
const MUTACAO = /mutation[\s\S]*(?:deployment|environment)/i;

const limpo = (texto: string) => texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function partir(comando: string): string[][] {
  const comandos: string[][] = [];
  let atual: string[] = [];
  let palavra = "";
  let tem = false;
  let aspa = "";
  let fundo = 0;
  const fecha = () => { if (tem) atual.push(palavra); palavra = ""; tem = false; };
  const encerra = () => { fecha(); if (atual.length) comandos.push(atual); atual = []; };
  const texto = comando.replace(/\\\r?\n/g, "");
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (aspa) {
      if (c === aspa) aspa = "";
      else if (c === "\\" && aspa === '"' && i + 1 < texto.length) palavra += texto[++i];
      else palavra += c;
      continue;
    }
    if (fundo) {
      palavra += c;
      if (c === "(") fundo++;
      if (c === ")" && --fundo === 0) {
        const inicio = palavra.lastIndexOf("$(");
        comandos.push(...partir(palavra.slice(inicio + 2, -1)));
        palavra = palavra.slice(0, inicio) + "X";
      }
      continue;
    }
    if (c === "$" && texto[i + 1] === "(") { palavra += "$("; tem = true; fundo = 1; i++; continue; }
    if (c === "'" || c === '"') { aspa = c; tem = true; continue; }
    if (c === "\\" && i + 1 < texto.length) { palavra += texto[++i]; tem = true; continue; }
    if (/[;&|\n`]/.test(c)) { encerra(); continue; }
    if (/\s/.test(c)) { fecha(); continue; }
    palavra += c; tem = true;
  }
  encerra();
  return comandos;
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

function metodoDe(palavras: string[]): string {
  for (let i = 0; i < palavras.length; i++) {
    const p = palavras[i];
    const colado = p.match(/^-[A-Za-z]*X(.+)$/) ?? p.match(/^--(?:method|request)=(.+)$/);
    if (colado) return colado[1].toUpperCase();
    if (/^-[A-Za-z]*X$/.test(p) || p === "--method" || p === "--request") return (palavras[i + 1] ?? "").toUpperCase();
  }
  return palavras.some((p) => FAZ_ESCRITA.test(p)) ? "POST" : "GET";
}

function caminhoDe(alvo: string): string {
  return alvo.replace(/^https?:\/\/[^/]+\//, "").replace(/^\/+/, "").replace(/^repos\/[^/]+\/[^/]+\//, "").replace(/\?.*$/, "");
}

function julgaGh(palavras: string[]): string | null {
  const alvos = semFlags(palavras.slice(1));
  if (alvos[0] === "workflow" && alvos[1] === "run") {
    const nome = limpo(alvos[2] ?? "");
    if (!nome || /fabrica|agente|^\d+$/.test(nome)) return "disparar o workflow da fábrica";
    return null;
  }
  if (alvos[0] !== "api") return null;
  const caminho = caminhoDe(alvos[1] ?? "");
  if (/^actions\/runs\/[^/]*\/approve$/i.test(caminho)) return "aprovar execução de workflow";
  if (caminho === "graphql") return MUTACAO.test(palavras.join(" ")) ? "mudar ambiente ou aprovar deployment pelo GraphQL" : null;
  if (metodoDe(palavras) === "GET") return null;
  return ESTRUTURA.test(caminho) ? "mudar ambiente, deployment, aprovação ou disparar workflow pela API" : null;
}

function julgaCurl(palavras: string[]): string | null {
  const alvos = palavras.filter((p) => /^https?:\/\//.test(p) || p.startsWith("/repos/"));
  for (const alvo of alvos) {
    const caminho = caminhoDe(alvo);
    if (/^actions\/runs\/[^/]*\/approve$/i.test(caminho)) return "aprovar execução de workflow";
    if (metodoDe(palavras) !== "GET" && ESTRUTURA.test(caminho)) return "mudar ambiente, deployment, aprovação ou disparar workflow pela API";
  }
  return null;
}

export function motivoDaAprovacao(comando: string): string | null {
  for (const bruto of partir(comando)) {
    const palavras = programa(bruto);
    const nome = (palavras[0] ?? "").split("/").pop();
    if ((nome === "bash" || nome === "sh") && palavras.includes("-c")) {
      const motivo = motivoDaAprovacao(palavras[palavras.indexOf("-c") + 1] ?? "");
      if (motivo) return motivo;
    }
    const motivo = nome === "gh" ? julgaGh(palavras) : nome === "curl" ? julgaCurl(palavras) : null;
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

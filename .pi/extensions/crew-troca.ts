import { execFile } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";
import { convertToLlm, serializeConversation } from "@earendil-works/pi-coding-agent";
import { corteDe, montarEstado, pedidoDeNotas } from "./lib/chief-estado.ts";
import { chiefDisse, estadosDaPagina, falasDe, guardarFalas } from "./lib/chief-falas.ts";
import { CHIEF_SESSION, chiefDir, chiefFolder } from "./lib/crew-chief.ts";

const CRESCE = 15000;
const PRAZO_DAS_NOTAS = 180000;
const DEPOIS_DA_VOLTA = 300;
const UM_DIA = 24 * 60 * 60 * 1000;

type Ligada = { tokens: number; modelo: string; pagina?: string };
type Prontas = { ate: string; notas: string };

const mensagensDe = (entries: any[]) => entries.flatMap((entry) => (entry.type === "message" ? [entry.message] : entry.type === "custom_message" ? [{ role: "custom", customType: entry.customType, content: entry.content, display: false, timestamp: Date.parse(entry.timestamp) }] : []));

function gravar(arquivo: string, texto: string) {
  fs.writeFileSync(`${arquivo}.tmp`, texto);
  fs.renameSync(`${arquivo}.tmp`, arquivo);
}

function desdeATroca(entries: any[]): { novas: any[]; resumo: string } {
  const n = entries.findLastIndex((entry) => entry.type === "compaction");
  if (n < 0) return { novas: entries, resumo: "" };
  const mantida = entries.findIndex((entry) => entry.id === entries[n].firstKeptEntryId);
  const novas = entries.slice(mantida < 0 ? n + 1 : mantida).filter((entry) => entry.type !== "compaction");
  return { novas, resumo: entries[n].summary };
}

function inicioDasFalas(entries: any[], novas: any[]): number {
  const ontem = new Date(Date.now() - UM_DIA).toISOString();
  const desde = novas[0]?.timestamp < ontem ? novas[0].timestamp : ontem;
  return Math.max(0, entries.findIndex((entry) => entry.timestamp >= desde));
}

export default function (pi: any) {
  let pasta: string | undefined;
  let raiz = "";
  let piso: number | undefined = 0;
  let prontas: Prontas | undefined;
  let escrevendo = false;

  const ligada = (): Ligada | undefined => {
    try { return pasta ? JSON.parse(fs.readFileSync(path.join(pasta, "chief.troca.json"), "utf8")) : undefined; }
    catch { return undefined; }
  };
  const registrar = (dados: object) => fs.appendFileSync(path.join(pasta!, "chief.trocas.jsonl"), `${JSON.stringify({ at: new Date().toISOString(), ...dados })}\n`);
  const arquivoDeNotas = () => path.join(pasta!, "chief.notas.md");

  const notasAtuais = (resumo: string) => (fs.existsSync(arquivoDeNotas()) ? fs.readFileSync(arquivoDeNotas(), "utf8") : resumo);

  const retrato = () => new Promise<string>((resolve) => {
    execFile("python3", [path.join(raiz, "scripts", "crew.py"), "troca", "retrato"], { cwd: raiz, timeout: 10000 }, (erro, saida) => resolve(erro ? "" : JSON.parse(saida).texto));
  });

  const escreverNotas = async (ctx: any, entries: any[], config: Ligada, sinal?: AbortSignal): Promise<Prontas> => {
    const { novas, resumo } = desdeATroca(entries);
    const [provedor, ...nome] = config.modelo.split("/");
    const modelo = ctx.modelRegistry.find(provedor, nome.join("/"));
    if (!modelo) throw new Error(`modelo ${config.modelo} não existe`);
    const prazo = AbortSignal.timeout(PRAZO_DAS_NOTAS);
    const texto = pedidoDeNotas(notasAtuais(resumo), serializeConversation(convertToLlm(mensagensDe(novas))));
    const resposta = await ctx.modelRegistry.complete(modelo, { messages: [{ role: "user", content: [{ type: "text", text: texto }], timestamp: Date.now() }] },
      { maxTokens: 16000, cacheRetention: "none", signal: sinal ? AbortSignal.any([sinal, prazo]) : prazo });
    const notas = resposta.content.filter((parte: any) => parte.type === "text").map((parte: any) => parte.text).join("\n").trim();
    if (resposta.stopReason !== "stop" || !notas.includes("### ")) throw new Error(`notas incompletas (${resposta.stopReason}: ${resposta.errorMessage ?? "sem seções"})`);
    registrar({ tipo: "notas", letras: notas.length, uso: resposta.usage });
    return { ate: entries.at(-1).id, notas };
  };

  const semNotas = (entries: any[]): Prontas => {
    const { novas, resumo } = desdeATroca(entries);
    const ditas = novas.map(chiefDisse).filter(Boolean).join("\n---\n").slice(-8000);
    return { ate: entries.at(-1).id, notas: `${notasAtuais(resumo)}\n\n### Trecho sem resumo (as notas falharam nesta troca)\n${ditas}` };
  };

  const trocar = async (ctx: any, limite: number) => {
    const uso = ctx.getContextUsage()?.tokens;
    if (uso == null) return;
    piso ??= uso;
    if (uso < limite || (uso < piso + CRESCE && piso > CRESCE * 2)) return;
    const entries = ctx.sessionManager.getBranch();
    escrevendo = true;
    try {
      prontas = await escreverNotas(ctx, entries, ligada()!).catch((erro) => {
        registrar({ tipo: "falha", erro: String(erro) });
        return semNotas(entries);
      });
    } finally { escrevendo = false; }
    if (ctx.isIdle()) ctx.compact();
  };

  pi.on("session_start", async (_evento: any, ctx: any) => {
    const folder = chiefFolder(ctx?.cwd ?? process.cwd());
    if (!folder || ctx.sessionManager.getSessionId() !== CHIEF_SESSION) return;
    raiz = folder;
    pasta = chiefDir(folder);
  });

  pi.on("agent_settled", async (_evento: any, ctx: any) => {
    const config = ligada();
    if (!config || escrevendo) return;
    if (prontas) {
      setTimeout(() => { if (ctx.isIdle()) ctx.compact(); }, DEPOIS_DA_VOLTA);
      return;
    }
    void trocar(ctx, config.tokens).catch((erro) => registrar({ tipo: "falha", erro: String(erro) }));
  });

  pi.on("session_before_compact", async (evento: any, ctx: any) => {
    const config = ligada();
    if (!config) return;
    const entries = evento.branchEntries;
    const usar = prontas ?? (await escreverNotas(ctx, entries, config, evento.signal).catch(() => semNotas(entries)));
    if (evento.signal?.aborted) return;
    const { novas, resumo } = desdeATroca(entries);
    const falas = guardarFalas(path.join(pasta!, "chief.falas.jsonl"), falasDe(entries.slice(inicioDasFalas(entries, novas))));
    const lidas = novas.findIndex((entry) => entry.id === usar.ate) + 1;
    const mantidas = corteDe(novas.slice(0, lidas));
    const summary = montarEstado({ falas, estadoDe: estadosDaPagina(config.pagina), respostas: novas.map(chiefDisse).filter(Boolean), notas: usar.notas, retrato: await retrato(), pasta: pasta! });
    if (resumo && !fs.existsSync(arquivoDeNotas())) gravar(path.join(pasta!, "chief.resumo-antigo.md"), resumo);
    gravar(arquivoDeNotas(), usar.notas);
    gravar(path.join(pasta!, "chief.estado.md"), summary);
    return { compaction: { summary, firstKeptEntryId: novas[mantidas]?.id ?? novas[lidas]?.id ?? null, tokensBefore: evento.preparation.tokensBefore } };
  });

  pi.on("session_compact", async (evento: any) => {
    prontas = undefined;
    piso = undefined;
    if (ligada()) registrar({ tipo: "troca", motivo: evento.reason, antes: evento.compactionEntry.tokensBefore, letras: evento.compactionEntry.summary.length, daExtensao: evento.fromExtension });
  });
}

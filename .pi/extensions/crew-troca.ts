import { execFile } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";
import { convertToLlm, serializeConversation } from "@earendil-works/pi-coding-agent";
import { corteDe, montarEstado, pedidoDeNotas } from "./lib/chief-estado.ts";
import { chiefDisse, estadosDaPagina, falasDe, guardarFalas, lerFalas } from "./lib/chief-falas.ts";
import { CHIEF_SESSION, chiefDir, chiefFolder, chiefName } from "./lib/crew-chief.ts";

const CRESCE = 15000;
const PRAZO_DAS_NOTAS = 180000;
const DEPOIS_DA_VOLTA = 300;
const REFAZER_NA_PONTE = Symbol.for("claude-bridge:markRebuildHooks");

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

function aindaNaoGuardadas(entries: any[], arquivo: string): any[] {
  const ultima = lerFalas(arquivo).at(-1)?.at;
  return ultima ? entries.filter((entry) => entry.timestamp >= ultima) : entries;
}

export default function (pi: any) {
  let pasta: string | undefined;
  let raiz = "";
  let nome = CHIEF_SESSION;
  let piso: number | undefined = 0;
  let prontas: Prontas | undefined;
  let escrevendo = false;
  let trocas = 0;

  const arquivo = (sufixo: string) => path.join(pasta!, `${nome}.${sufixo}`);
  const ligada = (): Ligada | undefined => {
    try { return pasta ? JSON.parse(fs.readFileSync(arquivo("troca.json"), "utf8")) : undefined; }
    catch { return undefined; }
  };
  const registrar = (dados: object) => fs.appendFileSync(arquivo("trocas.jsonl"), `${JSON.stringify({ at: new Date().toISOString(), ...dados })}\n`);
  const arquivoDeNotas = () => arquivo("notas.md");

  const notasAtuais = (resumo: string) => (fs.existsSync(arquivoDeNotas()) ? fs.readFileSync(arquivoDeNotas(), "utf8") : resumo);

  const retrato = () => new Promise<string>((resolve) => {
    execFile("python3", [path.join(raiz, "scripts", "crew.py"), "troca", "retrato"], { cwd: raiz, timeout: 10000 }, (erro, saida) => {
      try { resolve(erro ? "" : JSON.parse(saida).texto); } catch { resolve(""); }
    });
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

  const passouDoLimite = (uso: number | null | undefined, limite: number) => {
    if (uso == null) return false;
    if (piso === undefined) {
      piso = uso;
      registrar({ tipo: "depois", tokens: uso });
    }
    return uso >= limite && (uso >= piso + CRESCE || piso <= CRESCE * 2);
  };

  const preparar = async (ctx: any, config: Ligada) => {
    if (escrevendo || !passouDoLimite(ctx.getContextUsage()?.tokens, config.tokens)) return;
    const entries = ctx.sessionManager.getBranch();
    const antes = trocas;
    escrevendo = true;
    try {
      const feitas = await escreverNotas(ctx, entries, config).catch((erro) => {
        registrar({ tipo: "falha", erro: String(erro) });
        return semNotas(entries);
      });
      if (antes !== trocas) return;
      prontas = feitas;
    } finally { escrevendo = false; }
    if (ctx.isIdle()) ctx.compact();
  };
  const prepararSemEsperar = (ctx: any, config: Ligada) => void preparar(ctx, config).catch((erro) => registrar({ tipo: "falha", erro: String(erro) }));

  const montar = async (entries: any[], usar: Prontas, config: Ligada) => {
    const { novas, resumo } = desdeATroca(entries);
    const guardadas = arquivo("falas.jsonl");
    const falas = guardarFalas(guardadas, falasDe(aindaNaoGuardadas(entries, guardadas)));
    const lidas = novas.findIndex((entry) => entry.id === usar.ate) + 1;
    const mantidas = corteDe(novas.slice(0, lidas));
    const summary = montarEstado({ falas, estadoDe: estadosDaPagina(config.pagina, falas), respostas: novas.map(chiefDisse).filter(Boolean), notas: usar.notas, retrato: await retrato(), pasta: pasta! });
    if (resumo && !fs.existsSync(arquivoDeNotas())) gravar(arquivo("resumo-antigo.md"), resumo);
    gravar(arquivoDeNotas(), usar.notas);
    gravar(arquivo("estado.md"), summary);
    return { summary, firstKeptEntryId: novas[mantidas]?.id ?? novas[lidas]?.id ?? null };
  };

  const trocou = (motivo: string, antes: number, letras: number, daExtensao: boolean) => {
    trocas += 1;
    prontas = undefined;
    piso = undefined;
    if (ligada()) registrar({ tipo: "troca", motivo, antes, letras, daExtensao });
  };

  pi.on("session_start", async (_evento: any, ctx: any) => {
    const folder = chiefFolder(ctx?.cwd ?? process.cwd());
    const sessao = chiefName(ctx.sessionManager.getSessionId());
    if (!folder || !sessao) return;
    nome = sessao;
    raiz = folder;
    pasta = chiefDir(folder);
  });

  pi.on("turn_end", async (evento: any, ctx: any) => {
    const config = ligada();
    if (!config || evento.outcome !== "completed") return;
    if (!prontas) return prepararSemEsperar(ctx, config);
    const refazer = (globalThis as any)[REFAZER_NA_PONTE] as Set<(sessao: string, motivo: string) => void> | undefined;
    if (!refazer?.size) return;
    const troca = await montar(ctx.sessionManager.getBranch(), prontas, config);
    trocou("no meio da volta", ctx.getContextUsage()?.tokens, troca.summary.length, true);
    for (const avisar of refazer) avisar(nome, "crew-troca");
    return { entries: [...evento.entries, { type: "compaction", ...troca }] };
  });

  pi.on("agent_settled", async (_evento: any, ctx: any) => {
    const config = ligada();
    if (!config) return;
    if (prontas) setTimeout(() => { if (prontas && ctx.isIdle()) ctx.compact(); }, DEPOIS_DA_VOLTA);
    else prepararSemEsperar(ctx, config);
  });

  pi.on("session_before_compact", async (evento: any, ctx: any) => {
    const config = ligada();
    if (!config) return;
    const entries = evento.branchEntries;
    const usar = prontas ?? (await escreverNotas(ctx, entries, config, evento.signal).catch(() => semNotas(entries)));
    if (evento.signal?.aborted) return;
    return { compaction: { ...(await montar(entries, usar, config)), tokensBefore: evento.preparation.tokensBefore } };
  });

  pi.on("session_compact", async (evento: any) => {
    trocou(evento.reason, evento.compactionEntry.tokensBefore, evento.compactionEntry.summary.length, evento.fromExtension);
  });
}

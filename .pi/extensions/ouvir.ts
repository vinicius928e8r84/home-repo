import { execFileSync } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

const MARCA = "[[ouvir:";
const MAX_S = 60;
const QUEM_OUVE = ["openai-codex/gpt-6.3-astra"];

const DE_DENTRO = "ouvir chamado de dentro de outra ferramenta (codemode): o som não chega ao modelo e nada foi ouvido. Chame ouvir direto, fora do script.";

function nomeDo(model: any): string {
  return model?.id ? `${model.provider}/${model.id}` : "desconhecido";
}

export function exigirQuemOuve(model: any): void {
  const atual = nomeDo(model);
  if (QUEM_OUVE.includes(atual)) return;
  throw new Error(`O modelo desta conversa (${atual}) não recebe áudio: nada foi ouvido. Quem ouve é ${QUEM_OUVE.join(", ")}: peça a escuta a um worker com ele, ou diga que não ouviu.`);
}

export function cortar(caminho: string, inicio: number, fim: number): string {
  const duracao = Math.min(fim - inicio, MAX_S);
  if (!(duracao > 0)) throw new Error("fim_s deve ser maior que inicio_s");
  const saida = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "ouvir-")), "trecho.wav");
  execFileSync("ffmpeg", ["-v", "error", "-y", "-ss", String(inicio), "-t", String(duracao), "-i", caminho, "-ac", "1", "-ar", "16000", saida]);
  return saida;
}

export function troca(payload: any, forma: string, lerBase64 = (p: string) => fs.readFileSync(p).toString("base64")): any {
  if (!payload || !Array.isArray(payload.input)) return undefined;
  const extra: any[] = [];
  let mudou = false;
  const input = payload.input.map((item: any) => {
    if (item?.type !== "function_call_output" || typeof item.output !== "string" || !item.output.includes(MARCA)) return item;
    const achou = item.output.match(/\[\[ouvir:([^\]]+)\]\]/);
    if (!achou) return item;
    const dados = lerBase64(achou[1]);
    const audio = process.env.OUVIR_SHAPE === "legacy"
      ? { type: "input_audio", input_audio: { data: dados, format: "wav" } }
      : { type: "input_audio", audio_url: `data:audio/wav;base64,${dados}` };
    mudou = true;
    if (forma === "output") {
      return { ...item, output: [{ type: "input_text", text: "Audio anexado." }, audio] };
    }
    extra.push({ type: "message", role: "user", content: [{ type: "input_text", text: "Este e o audio pedido pela ferramenta ouvir:" }, audio] });
    return { ...item, output: "Audio anexado na proxima mensagem." };
  });
  if (!mudou) return undefined;
  return { ...payload, input: [...input, ...extra] };
}

export function semSom(payload: any, atual: string): any {
  if (!payload || !Array.isArray(payload.input)) return undefined;
  const comMarca = (item: any) => item?.type === "function_call_output" && typeof item.output === "string" && item.output.includes(MARCA);
  if (!payload.input.some(comMarca)) return undefined;
  const output = `Som ouvido antes por outro modelo. O modelo atual (${atual}) não recebe áudio, então o som não foi anexado.`;
  return { ...payload, input: payload.input.map((item: any) => (comMarca(item) ? { ...item, output } : item)) };
}

export default function (pi: any) {
  pi.registerTool({
    name: "ouvir",
    label: "Ouvir",
    description: "Ouve um trecho de audio (ate 60 s) de um arquivo local. O audio chega ao modelo como entrada de audio. So funciona com o gpt-6.3-astra; nos outros da erro.",
    parameters: {
      type: "object",
      properties: {
        caminho: { type: "string" },
        inicio_s: { type: "number" },
        fim_s: { type: "number" },
      },
      required: ["caminho", "inicio_s", "fim_s"],
    },
    async execute(...partes: any[]) {
      const [, args, , , ctx] = partes;
      exigirQuemOuve(ctx?.model);
      const wav = cortar(args.caminho, args.inicio_s, args.fim_s);
      return { content: [{ type: "text", text: `${MARCA}${wav}]]` }], details: {} };
    },
  });

  pi.on("tool_call", (event: any) => (event.toolName === "ouvir" && event.parentToolCallId ? { block: true, reason: DE_DENTRO } : undefined));

  pi.on("before_provider_request", (event: any, ctx: any) => {
    const atual = nomeDo(ctx?.model);
    if (!QUEM_OUVE.includes(atual)) return semSom(event.payload, atual);
    const novo = troca(event.payload, process.env.OUVIR_FORMA || "user");
    if (novo && process.env.OUVIR_LOG) fs.appendFileSync(process.env.OUVIR_LOG, `payload com audio (forma ${process.env.OUVIR_FORMA || "user"})\n`);
    return novo;
  });

  pi.on("after_provider_response", (event: any) => {
    if (process.env.OUVIR_LOG && event.status >= 400) fs.appendFileSync(process.env.OUVIR_LOG, `HTTP ${event.status}\n`);
  });
}

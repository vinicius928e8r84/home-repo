import { CHIEF_SESSION, chiefFolder } from "./lib/crew-chief.ts";
import { atalhoDeMerge, espera, SAIDA, SAIDA_DO_MERGE, TETO_SEGUNDOS } from "./lib/chief-trava.ts";

export default function (pi: any) {
  const ehOChief = (ctx: any) => ctx?.sessionManager?.getSessionId?.() === CHIEF_SESSION && Boolean(chiefFolder(ctx?.cwd ?? process.cwd()));

  pi.on("tool_call", async (event: any, ctx: any) => {
    if (event.toolName !== "bash" || !ehOChief(ctx)) return;
    const comando = String(event.input?.command ?? "");
    const atalho = atalhoDeMerge(comando);
    if (atalho) return { block: true, reason: `O chief não junta PR por atalho: ${atalho} passa por cima da proteção da main. ${SAIDA_DO_MERGE}` };
    const motivo = espera(comando);
    if (motivo) return { block: true, reason: `O chief não espera parado: ${motivo} prende a conversa com o dono. ${SAIDA}` };
    const pedido = Number(event.input.timeout);
    event.input.timeout = pedido > 0 ? Math.min(pedido, TETO_SEGUNDOS) : TETO_SEGUNDOS;
  });

  pi.on("tool_result", async (event: any, ctx: any) => {
    if (event.toolName !== "bash" || !event.isError || !ehOChief(ctx)) return;
    const cortado = event.content?.some((parte: any) => /Command timed out after/.test(parte?.text ?? ""));
    if (cortado) return { content: [...event.content, { type: "text", text: `O comando foi cortado no meio e pode ter feito só uma parte: confira o que já foi feito (push, merge, worker, issue) antes de repetir. Comando do chief tem teto de ${TETO_SEGUNDOS} s. ${SAIDA}` }] };
  });
}

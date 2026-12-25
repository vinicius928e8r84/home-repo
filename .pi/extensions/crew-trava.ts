import { CHIEF_SESSION, chiefFolder, chiefName } from "./lib/crew-chief.ts";
import { atalhoDeMerge, espera, recusaDaFrente, SAIDA, SAIDA_DO_MERGE, TETO_SEGUNDOS } from "./lib/chief-trava.ts";

function motivoDaRecusa(comando: string, frente: boolean): string | undefined {
  const daFrente = frente ? recusaDaFrente(comando) : undefined;
  if (daFrente) return daFrente;
  const atalho = atalhoDeMerge(comando);
  if (atalho) return `O chief não junta PR por atalho: ${atalho} passa por cima da proteção da main. ${SAIDA_DO_MERGE}`;
  const motivo = espera(comando);
  return motivo ? `O chief não espera parado: ${motivo} prende a conversa com o dono. ${SAIDA}` : undefined;
}

export default function (pi: any) {
  const nomeDe = (ctx: any) => chiefName(ctx?.sessionManager?.getSessionId?.());
  const ehOChief = (ctx: any) => Boolean(nomeDe(ctx)) && Boolean(chiefFolder(ctx?.cwd ?? process.cwd()));

  pi.on("tool_call", async (event: any, ctx: any) => {
    if (event.toolName !== "bash" || !ehOChief(ctx)) return;
    const reason = motivoDaRecusa(String(event.input?.command ?? ""), nomeDe(ctx) !== CHIEF_SESSION);
    if (reason) return { block: true, reason };
    const pedido = Number(event.input.timeout);
    event.input.timeout = pedido > 0 ? Math.min(pedido, TETO_SEGUNDOS) : TETO_SEGUNDOS;
  });

  pi.on("tool_result", async (event: any, ctx: any) => {
    if (event.toolName !== "bash" || !event.isError || !ehOChief(ctx)) return;
    const cortado = event.content?.some((parte: any) => /Command timed out after/.test(parte?.text ?? ""));
    if (cortado) return { content: [...event.content, { type: "text", text: `O comando foi cortado no meio e pode ter feito só uma parte: confira o que já foi feito (push, merge, worker, issue) antes de repetir. Comando do chief tem teto de ${TETO_SEGUNDOS} s. ${SAIDA}` }] };
  });
}

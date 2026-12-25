const ENDERECO = /actions\/runs\/[^\s'"]*\/approve|pending_deployments|\/environments\b|\/deployments\b/i;
const ESCRITA = /(?:^|\s)(?:-X\s*|--request[=\s]+|--method[=\s]+)(?:POST|PUT|PATCH|DELETE)\b|(?:^|\s)(?:-f|-F|-d|--field|--raw-field|--input|--data[\w-]*)(?:\s|=)/i;
const DISPARO = /\bgh\s+workflow\s+run\b[^;&|\n]*(?:fabrica|agente)/i;

export const SAIDA =
  "Aprovar execução, mexer em ambiente e disparar a fábrica é clique de gente, no GitHub, pelo dono. " +
  "Isto é cinto, não cadeado: segura quem não quer burlar, não quem quer. " +
  "Reexecutar, cancelar e acompanhar checks (`gh run rerun`, `cancel`, `watch`) continuam liberados.";

export function motivoDaAprovacao(comando: string): string | null {
  const linha = comando.replace(/\\\n/g, " ");
  if (/actions\/runs\/[^\s'"]*\/approve/i.test(linha)) return "aprovar execução de workflow";
  if (ENDERECO.test(linha) && ESCRITA.test(linha)) return "mudar ambiente, deployment ou aprovação pela API";
  if (DISPARO.test(linha)) return "disparar o workflow da fábrica";
  return null;
}

export default function (pi: any) {
  pi.on("tool_call", async (event: any) => {
    if (event.toolName !== "bash") return;
    const motivo = motivoDaAprovacao(String(event.input?.command ?? ""));
    if (motivo) return { block: true, reason: `Bloqueado: ${motivo}. ${SAIDA}` };
  });
}

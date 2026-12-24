export const TETO_SEGUNDOS = 120;
const SLEEP_MAXIMO = 20;
const SLEEP_DE_LACO = 5;

export const SAIDA =
  "Rode em segundo plano e siga com o dono: `python3 scripts/crew.py avise --nome \"o que é\" -- <comando>`. " +
  "O aviso com o resultado chega sozinho quando acabar; não fique perguntando se já acabou. " +
  "Com laço ou pipe: `avise -- bash -c '...'`.";

const FIM = String.raw`(?=[;\n&|]|$)`;
const TEXTO = String.raw`'[^']*'|"(?:\\.|[^"\\])*"`;

function semHeredoc(comando: string): string {
  return comando.replace(/^([^\n]*)<<-?[ \t]*(['"]?)(\w+)\2([^\n]*)\n([\s\S]*?)\n[ \t]*\3[ \t]*(?=\n|$)/gm, (...partes) => {
    const [, antes, , , depois, corpo] = partes;
    return /(?:^|[;&|]|\s)(?:bash|sh|ssh)\b[^;&|]*$/.test(antes) ? `${antes}${depois}\n${corpo}` : `${antes}${depois}`;
  });
}

function semAspas(comando: string): string {
  const executado = new RegExp(String.raw`(\b(?:bash|sh)\s+-\w*c\s+|\bssh\s+[^'"\n;|&]*\s)(${TEXTO})|(${TEXTO})`, "g");
  return comando.replace(executado, (_tudo, abre, corpo) => (abre ? `${abre}(${corpo.slice(1, -1)})` : "Q"));
}

function semDestacado(comando: string): string {
  const resto = String.raw`(?:${TEXTO}|\\\n|[^;\n&|'"])*`;
  return comando
    .replace(new RegExp(String.raw`\bcrew\.py["']?\s+avise\b${resto}`, "g"), " ")
    .replace(new RegExp(String.raw`\bsystemd-run\b${resto}`, "g"), (trecho) => (/\s--(?:scope|wait|pipe|pty)\b/.test(trecho) ? trecho : " "));
}

function semParenteses(comando: string): string {
  let antes = comando;
  for (;;) {
    const depois = antes.replace(/\$\(([^()]*)\)|\(([^()]*)\)([^\n;&|()]*&(?!&))?/g, (_tudo, trocado, corpo, fundo) => (fundo ? " " : ` ${trocado ?? corpo} `));
    if (depois === antes) return depois;
    antes = depois;
  }
}

function semFundo(comando: string): string {
  return semParenteses(comando)
    .replace(/\b(?:for|while|until)\b(?:(?!\bdone\b)[\s\S])*\bdone\b[^\n;&|]*&(?!&)/g, " ")
    .replace(/(^|[\n;]|(?<!&)&(?!&))(?:[^\n;&]|&&)*(?<!&)&(?!&)/g, "$1 ");
}

function semRedirecionar(comando: string): string {
  return comando.replace(/\d?>&\d|&>>?/g, " ");
}

export function comandoLimpo(comando: string): string {
  return semFundo(semRedirecionar(semAspas(semDestacado(semRedirecionar(semHeredoc(comando))))));
}

function sleeps(comando: string): number[] {
  const unidades: Record<string, number> = { s: 1, m: 60, h: 3600, d: 86400 };
  const achados = [...comando.matchAll(/\bsleep\s+(?:(\d+(?:\.\d+)?)([smhd]?)(?![\d>])|\$|Q)/g)];
  return achados.map(([, numero, unidade]) => (numero ? Number(numero) * (unidades[unidade] ?? 1) : SLEEP_MAXIMO));
}

function lacoQueEspera(comando: string): boolean {
  const lacos = comando.match(/\b(?:for|while|until)\b(?:(?!\bdone\b)[\s\S])*\bdone\b/g) ?? [];
  return lacos.some((laco) => sleeps(laco).some((segundos) => !laco.startsWith("for") || segundos >= SLEEP_DE_LACO));
}

export function espera(comando: string): string | undefined {
  const limpo = comandoLimpo(comando);
  if (/\bgh\s+run\s+watch\b/.test(limpo)) return "`gh run watch`";
  if (new RegExp(String.raw`\bgh\s+pr\s+checks\b[^\n;|&]*--watch`).test(limpo)) return "`gh pr checks --watch`";
  if (/\btail\s+(?:-\w*[fF]\b|[^\n;|&]*(?:--follow|--pid))/.test(limpo)) return "`tail -f`";
  if (new RegExp(String.raw`(?:^|[\s/])mescla\.sh\b[^\n;|&]*${FIM}`).test(limpo) && !/\b(?:cat|sed|rm|chmod|ls|grep)\s[^\n;|&]*mescla\.sh/.test(limpo)) return "`mescla.sh`";
  if (lacoQueEspera(limpo)) return "laço com `sleep`";
  const segundos = sleeps(limpo).reduce((soma, valor) => soma + valor, 0);
  return segundos >= SLEEP_MAXIMO ? `\`sleep\` de ${segundos} s` : undefined;
}

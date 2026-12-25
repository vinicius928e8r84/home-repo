const PROFUNDIDADE_LIVRE = 3;
const SEGUNDOS_LIVRES = 20;

const PEDACO = /\\\n|(?<![^\s;&|(])#[^\n]*|\$?\(|[\n;&|()`]|(?:'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\[^\n]|\$(?!\()|[^\s;&|()`'"\\$])+/g;
const ABRE_SHELL = /(?:^|[;&|]|\s)(?:bash|sh|ssh)\b[^;&|]*$/;
const SEPARADOR = /^(?:\$?\(|[\n;&|()`])$/;
const SAIDA_DE_OUTRO = /^(?:\$\(|`)$/;
const ANTES_DO_COMANDO = /^(?:\w+=.*|-.*|\d+[smh]?|sudo|nice|ionice|time|timeout|nohup|setsid|env|command|do|then|else|if|while|until|!|\{)$/s;
const TUDO = /^(?:\/|(?:~|\$HOME|\$\{HOME\}|\/home|\/home\/[^/]+|\/Users|\/Users\/[^/]+|\/root)\/?|(?:~|\$HOME|\$\{HOME\}|\/home|\/home\/[^/]+|\/Users|\/Users\/[^/]+)?\/\*)$/;

type Comando = { nome: string; args: string[]; teto: number };

const semAspas = (palavra: string) => palavra.replace(/'([^']*)'|"((?:\\[\s\S]|[^"\\])*)"|\\([\s\S])/g, (_tudo, a, b, c) => a ?? b ?? c);

function semHeredoc(comando: string): string {
  return comando.replace(/^([^\n]*)<<-?[ \t]*(['"]?)(\w+)\2([^\n]*)\n([\s\S]*?)\n[ \t]*\3[ \t]*(?=\n|$)/gm, (...partes) => {
    const [, antes, , , depois, corpo] = partes;
    return ABRE_SHELL.test(antes) ? `${antes}${depois}\n${corpo}` : `${antes}${depois}`;
  });
}

function dentroDasAspas(palavra: string): string[] {
  return palavra.includes('"') ? [...palavra.matchAll(/\$\(((?:[^()]|\([^()]*\))*)\)/g)].map(([, dentro]) => dentro) : [];
}

function separar(texto: string): { partes: string[][]; internos: string[] } {
  const partes: string[][] = [[]];
  const internos: string[] = [];
  for (const [pedaco] of texto.matchAll(PEDACO)) {
    if (SEPARADOR.test(pedaco)) {
      if (SAIDA_DE_OUTRO.test(pedaco)) partes.at(-1)!.push(pedaco);
      partes.push([]);
    }
    if (!SEPARADOR.test(pedaco) && pedaco !== "\\\n" && !pedaco.startsWith("#")) {
      partes.at(-1)!.push(semAspas(pedaco));
      internos.push(...dentroDasAspas(pedaco));
    }
  }
  return { partes, internos };
}

function outroShell(nome: string, args: string[]): string[] {
  if (nome === "eval") return [args.join(" ")];
  if (nome === "ssh") return [args.filter((arg) => /\s/.test(arg)).join("\n")];
  const c = /^(?:bash|sh)$/.test(nome) ? args.findIndex((arg) => /^-\w*c$/.test(arg)) : -1;
  return c < 0 ? [] : args.slice(c + 1, c + 2);
}

function comandosDe(texto: string): Comando[] {
  const { partes, internos } = separar(texto);
  const achados = partes.flatMap((palavras) => {
    const inicio = palavras.findIndex((palavra) => !ANTES_DO_COMANDO.test(palavra));
    if (inicio < 0) return [];
    const nome = palavras[inicio].replace(/^.*\//, "");
    const args = palavras.slice(inicio + 1);
    const tempo = palavras.slice(0, inicio).join(" ").match(/\btimeout (?:-\S+ )*(\d+)s?(?: |$)/);
    return [{ nome, args, teto: tempo ? Number(tempo[1]) : Infinity }, ...outroShell(nome, args).flatMap(comandosDe)];
  });
  return [...achados, ...internos.flatMap(comandosDe)];
}

const soltos = (args: string[]) => args.filter((arg) => !arg.startsWith("-"));

function semPadrao(args: string[]): string[] {
  const jaTem = args.some((arg) => /^(?:-[a-zA-Z]*[ef]|--regexp.*|--file.*|--files)$/.test(arg));
  return soltos(args).slice(jaTem ? 0 : 1);
}

function pastasDoFind(args: string[]): string[] {
  const resto = args.slice(Math.max(0, args.findIndex((arg) => !/^-(?:[HLP]|O\d)$/.test(arg))));
  const fim = resto.findIndex((arg) => /^[-(!]/.test(arg));
  const pastas = fim < 0 ? resto : resto.slice(0, fim);
  return pastas.length ? pastas : ["."];
}

const PASTAS: Record<string, (args: string[]) => string[]> = {
  find: pastasDoFind,
  rg: semPadrao,
  fd: semPadrao,
  fdfind: semPadrao,
  grep: (args) => (args.some((arg) => /^(?:-[a-zA-Z]*[rR][a-zA-Z]*|--(?:dereference-)?recursive)$/.test(arg)) ? semPadrao(args) : []),
  du: soltos,
  ls: (args) => (args.some((arg) => /^(?:-[a-zA-Z]*R[a-zA-Z]*|--recursive)$/.test(arg)) ? soltos(args) : []),
};

function raso({ nome, args }: Comando): boolean {
  if (nome === "du") return false;
  const fundo = args.join(" ").match(/(?:^| )(?:-maxdepth|--max-depth|-d)[ =]?(\d+)\b/);
  return Boolean(fundo) && Number(fundo![1]) <= PROFUNDIDADE_LIVRE;
}

export function varredura(comando: string): string | undefined {
  let pasta = "";
  for (const atual of comandosDe(semHeredoc(comando))) {
    if (atual.nome === "cd") pasta = atual.args[0] ?? "~";
    if (!Object.hasOwn(PASTAS, atual.nome) || atual.teto <= SEGUNDOS_LIVRES || raso(atual)) continue;
    const tudo = PASTAS[atual.nome](atual.args).find((alvo) => TUDO.test(/^\.\/?$/.test(alvo) ? pasta : alvo));
    if (tudo) return `${atual.nome} ${tudo}`;
  }
  return undefined;
}

export function recusarVarredura(evento: any): { block: true; reason: string } | undefined {
  const achado = evento?.toolName === "bash" ? varredura(String(evento.input?.command ?? "")) : undefined;
  if (!achado) return undefined;
  return {
    block: true,
    reason:
      `Nada foi rodado: \`${achado}\` varre o disco inteiro, leva minutos e atrasa todos os agentes. ` +
      `Procure numa pasta certa (código: \`git ls-files | grep nome\`), ou com \`find … -maxdepth ${PROFUNDIDADE_LIVRE}\`. ` +
      `Não sabe a pasta? \`timeout ${SEGUNDOS_LIVRES} find …\` corta sozinho. Precisa mesmo de tudo: \`python3 scripts/crew.py pesado -- <comando>\`.`,
  };
}

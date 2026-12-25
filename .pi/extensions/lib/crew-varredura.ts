import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { fileURLToPath } from "node:url";

const PROFUNDIDADE_LIVRE = 3;
const SEGUNDOS_LIVRES = 20;

const PEDACO = /\\\n|(?<![^\s;&|(])#[^\n]*|\$?\(|[\n;&|()`]|(?:'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\[^\n]|\$(?!\()|[^\s;&|()`'"\\$])+/g;
const ABRE_SHELL = /(?:^|[;&|]|\s)(?:bash|sh|ssh)\b[^;&|]*$/;
const SEPARADOR = /^(?:\$?\(|[\n;&|()`])$/;
const SAIDA_DE_OUTRO = /^(?:\$\(|`)$/;
const ANTES_DO_COMANDO = /^(?:\w+=.*|-.*|\d+(?:\.\d+)?[smhd]?|sudo|nice|ionice|time|timeout|nohup|setsid|env|command|do|then|else|if|while|until|!|\{)$/s;
const TUDO = /^(?:\/|(?:~|\$HOME|\$\{HOME\}|\/home|\/home\/[^/]+|\/Users|\/Users\/[^/]+|\/root)\/?|(?:~|\$HOME|\$\{HOME\}|\/home|\/home\/[^/]+|\/Users|\/Users\/[^/]+)?\/\*)$/;

const DESVIO = /^\d*[<>]/;
const DESVIO_SOLTO = /^\d*[<>]+$/;
const CANO = /(?:^|[^|])\|&?\n*$/;
const VALOR_DO_TIMEOUT = /^(?:-[ks]|--signal|--kill-after)$/;
const EM_SEGUNDOS: Record<string, number> = { s: 1, m: 60, h: 3600, d: 86400 };

type Parte = { palavras: string[]; doCano: boolean };
type Comando = { nome: string; args: string[]; teto: number; doCano: boolean };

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

function semDesvios(pedacos: string[]): string[] {
  return pedacos.filter((pedaco, i) => !DESVIO.test(pedaco) && !(i > 0 && DESVIO_SOLTO.test(pedacos[i - 1])));
}

function separar(texto: string): { partes: Parte[]; internos: string[] } {
  const partes: Parte[] = [{ palavras: [], doCano: false }];
  let entre = "";
  for (const [pedaco] of texto.matchAll(PEDACO)) {
    if (pedaco === "\\\n" || pedaco.startsWith("#")) continue;
    if (SEPARADOR.test(pedaco)) {
      if (SAIDA_DE_OUTRO.test(pedaco)) partes.at(-1)!.palavras.push(pedaco);
      entre += pedaco;
      partes.push({ palavras: [], doCano: CANO.test(entre) });
      continue;
    }
    entre = "";
    partes.at(-1)!.palavras.push(pedaco);
  }
  const limpas = partes.map(({ palavras, doCano }) => ({ palavras: semDesvios(palavras), doCano }));
  return {
    partes: limpas.map(({ palavras, doCano }) => ({ palavras: palavras.map(semAspas), doCano })),
    internos: partes.flatMap(({ palavras }) => palavras.flatMap(dentroDasAspas)),
  };
}

function outroShell(nome: string, args: string[]): string[] {
  if (nome === "eval") return [args.join(" ")];
  if (nome === "ssh") return [args.filter((arg) => /\s/.test(arg)).join("\n")];
  const c = /^(?:bash|sh)$/.test(nome) ? args.findIndex((arg) => /^-\w*c$/.test(arg)) : -1;
  return c < 0 ? [] : args.slice(c + 1, c + 2);
}

function segundos(tempo: string): number {
  return Number.parseFloat(tempo) * (EM_SEGUNDOS[tempo.at(-1)!] ?? 1);
}

function tirarTimeout(palavras: string[]): { palavras: string[]; teto: number } {
  const inicio = palavras.indexOf("timeout");
  if (inicio < 0 || !palavras.slice(0, inicio).every((palavra) => ANTES_DO_COMANDO.test(palavra))) return { palavras, teto: Infinity };
  const resto = palavras.slice(inicio + 1);
  while (resto.length && resto[0].startsWith("-")) resto.splice(0, VALOR_DO_TIMEOUT.test(resto[0]) ? 2 : 1);
  return { palavras: resto.slice(1), teto: segundos(resto[0] ?? "") };
}

function comandosDe(texto: string): Comando[] {
  const { partes, internos } = separar(texto);
  const achados = partes.flatMap((parte) => {
    const { palavras, teto } = tirarTimeout(parte.palavras);
    const inicio = palavras.findIndex((palavra) => !ANTES_DO_COMANDO.test(palavra));
    if (inicio < 0) return [];
    const nome = palavras[inicio].replace(/^.*\//, "");
    const args = palavras.slice(inicio + 1);
    return [{ nome, args, teto, doCano: parte.doCano }, ...outroShell(nome, args).flatMap(comandosDe)];
  });
  return [...achados, ...internos.flatMap(comandosDe)];
}

const COM_VALOR: Record<string, RegExp> = {
  grep: /^(?:-[^-efABCmdD]*[efABCmdD]|--(?:regexp|file|include|exclude|exclude-dir|max-count|context|after-context|before-context))$/,
  rg: /^(?:-[^-efABCmtTgjMdrE]*[efABCmtTgjMdrE]|--(?:regexp|file|type|type-not|glob|iglob|max-count|max-depth|threads|context|after-context|before-context|sort|replace))$/,
  fd: /^(?:-[^-eEtdjSco]*[eEtdjSco]|--(?:extension|exclude|type|max-depth|size|color|owner|threads))$/,
  du: /^(?:-[^-dtBX]*[dtBX]|--(?:max-depth|threshold|exclude|block-size))$/,
  ls: /^(?:-[^-IwT]*[IwT]|--(?:ignore|width|hide))$/,
};
const PADRAO_DITO = /^(?:-[a-zA-Z]*[ef]|--regexp.*|--file.*|--files)$/;

const soltos = (nome: string, args: string[]) => args.filter((arg, i) => !arg.startsWith("-") && !(i > 0 && COM_VALOR[nome].test(args[i - 1])));

const ouAqui = (pastas: string[]) => (pastas.length ? pastas : ["."]);

function semPadrao(nome: string, args: string[]): string[] {
  const jaTem = args.some((arg) => PADRAO_DITO.test(arg));
  return ouAqui(soltos(nome, args).slice(jaTem ? 0 : 1));
}

function pastasDoFind(args: string[]): string[] {
  const resto = args.slice(Math.max(0, args.findIndex((arg) => !/^-(?:[HLP]|O\d)$/.test(arg))));
  const fim = resto.findIndex((arg) => /^[-(!]/.test(arg));
  const pastas = fim < 0 ? resto : resto.slice(0, fim);
  return ouAqui(pastas);
}

const PASTAS: Record<string, (args: string[]) => string[]> = {
  find: pastasDoFind,
  rg: (args) => semPadrao("rg", args),
  fd: (args) => ouAqui(soltos("fd", args).slice(1)),
  fdfind: (args) => ouAqui(soltos("fd", args).slice(1)),
  grep: (args) => (args.some((arg) => /^(?:-[a-zA-Z]*[rR][a-zA-Z]*|--(?:dereference-)?recursive)$/.test(arg)) ? semPadrao("grep", args) : []),
  du: (args) => ouAqui(soltos("du", args)),
  ls: (args) => (args.some((arg) => /^(?:-[a-zA-Z]*R[a-zA-Z]*|--recursive)$/.test(arg)) ? ouAqui(soltos("ls", args)) : []),
};

function raso({ nome, args }: Comando): boolean {
  if (nome === "du") return false;
  const fundo = args.join(" ").match(/(?:^| )(?:-maxdepth|--max-depth|-d)[ =]?(\d+)\b/);
  return Boolean(fundo) && Number(fundo![1]) <= PROFUNDIDADE_LIVRE;
}

const lePeloCano = ({ nome, args, doCano }: Comando) => doCano && nome === "rg" && soltos("rg", args).length < 2;

const livre = (atual: Comando) => !Object.hasOwn(PASTAS, atual.nome) || atual.teto <= SEGUNDOS_LIVRES || raso(atual) || lePeloCano(atual);

type Achado = { nome: string; pasta: string };

export function varredura(comando: string): Achado | undefined {
  let pasta = "";
  for (const atual of comandosDe(semHeredoc(comando))) {
    if (atual.nome === "cd") pasta = atual.args[0] ?? "~";
    if (livre(atual)) continue;
    const tudo = PASTAS[atual.nome](atual.args).map((alvo) => (/^\.\/?$/.test(alvo) ? pasta : alvo)).find((alvo) => TUDO.test(alvo));
    if (tudo) return { nome: atual.nome, pasta: tudo };
  }
  return undefined;
}

function caminhoDoCrew(): string | undefined {
  const daqui = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "scripts", "crew.py");
  return [daqui, path.join(os.homedir(), "home-repo", "scripts", "crew.py")].find((arquivo) => fs.existsSync(arquivo));
}

const NUMA_PASTA = "Procure numa pasta certa (código: `git grep` ou `git ls-files | grep nome`)";
const EM_VEZ: Record<string, string> = {
  find: `${NUMA_PASTA}, ou com \`find … -maxdepth ${PROFUNDIDADE_LIVRE}\`.`,
  du: "Meça uma pasta certa (`du -sh pasta/*`). Espaço livre no disco: `df -h`.",
  ls: "Liste uma pasta certa (`ls -R pasta`), ou só o primeiro nível, sem `-R`.",
};

export function recusarVarredura(evento: any): { block: true; reason: string } | undefined {
  const achado = evento?.toolName === "bash" ? varredura(String(evento.input?.command ?? "")) : undefined;
  if (!achado) return undefined;
  const crew = caminhoDoCrew();
  return {
    block: true,
    reason: [
      `Nada foi rodado: \`${achado.nome} ${achado.pasta}\` varre o disco inteiro, leva minutos e atrasa todos os agentes.`,
      EM_VEZ[achado.nome] ?? `${NUMA_PASTA}.`,
      `Não sabe a pasta? \`timeout ${SEGUNDOS_LIVRES} ${achado.nome} …\` corta sozinho.`,
      ...(crew ? [`Precisa mesmo de tudo: \`python3 ${crew} pesado -- <comando>\`.`] : []),
    ].join(" "),
  };
}

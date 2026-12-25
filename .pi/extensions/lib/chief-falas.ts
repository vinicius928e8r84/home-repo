import * as crypto from "node:crypto";
import * as fs from "node:fs";
import * as path from "node:path";
import { classifyFirstmateCurrentOperationalText } from "./fm-operational-input.ts";

export type Fala = { chave: string; tipo: "dono" | "pergunta"; at: string; texto: string; id?: string; antes?: string; fechada?: string };

const AVISO = /^\[(?:mesa|time|resumo|rotina)\]/;
const DA_PAGINA = /^\[mesa\] (?:novo na página do dono|na lista do dono sem jeito)/;
const INSTRUCAO = / \|\| (?:Para ele ler a resposta|Ao repassar)[^\n]*/g;
const RESPOSTA_CURTA = 200;

export function textoDe(content: any): string {
  if (typeof content === "string") return content;
  return (content ?? []).map((parte: any) => (parte.type === "text" ? parte.text : parte.type === "image" ? "(imagem)" : "")).filter(Boolean).join("\n");
}

export function chiefDisse(entry: any): string {
  const mensagem = entry.type === "message" && entry.message.role === "assistant" ? entry.message : undefined;
  return mensagem && mensagem.stopReason !== "toolUse" ? textoDe(mensagem.content).trim() : "";
}

function doAviso(texto: string): string[] {
  const falas: string[] = [];
  let aberta = false;
  for (const linha of texto.split("\n")) {
    if (AVISO.test(linha)) {
      aberta = linha.startsWith("[mesa]") && !DA_PAGINA.test(linha);
      if (aberta) falas.push(linha.slice("[mesa] ".length));
    } else if (aberta) falas[falas.length - 1] += `\n${linha}`;
  }
  return falas.map((fala) => fala.replace(INSTRUCAO, "").trim());
}

function perguntasDoChief(entry: any): string[] {
  const dita = chiefDisse(entry);
  if (dita) return dita.includes("?") ? [dita] : [];
  if (entry.type !== "message" || entry.message.role !== "assistant") return [];
  const comandos = entry.message.content.filter((parte: any) => parte.type === "toolCall").map((parte: any) => String(parte.arguments?.command ?? ""));
  return comandos.flatMap((comando: string) => comando.split(/(?=\bresponder\.py\b)/).slice(1).filter((trecho) => trecho.includes("?")).map((trecho) => trecho.split("\n")[0].slice("responder.py ".length)));
}

export function falasDe(entries: any[]): Fala[] {
  const falas: Fala[] = [];
  let antes = "";
  for (const entry of entries) {
    const guarda = (tipo: Fala["tipo"], textos: string[]) => textos.forEach((texto, n) => {
      const contexto = tipo === "dono" && texto.length < RESPOSTA_CURTA && antes ? { antes } : {};
      const id = tipo === "dono" ? /\(([mr]-\w+)\)/.exec(texto)?.[1] : undefined;
      falas.push({ chave: `${entry.id}:${tipo[0]}${n}`, tipo, at: entry.timestamp, texto, ...(id ? { id } : {}), ...contexto });
    });
    if (entry.type === "message" && entry.message.role === "user") {
      const texto = textoDe(entry.message.content).trim();
      if (texto && !classifyFirstmateCurrentOperationalText(texto)) guarda("dono", [texto]);
    }
    if (entry.type === "custom_message") guarda("dono", doAviso(textoDe(entry.content)));
    guarda("pergunta", perguntasDoChief(entry));
    antes = chiefDisse(entry).slice(-300) || antes;
  }
  return falas;
}

function linhas(arquivo: string): any[] {
  if (!fs.existsSync(arquivo)) return [];
  return fs.readFileSync(arquivo, "utf8").split("\n").filter(Boolean).flatMap((linha) => {
    try { return [JSON.parse(linha)]; } catch { return []; }
  });
}

export function lerFalas(arquivo: string): Fala[] {
  const falas = new Map<string, Fala>();
  for (const linha of linhas(arquivo)) falas.set(linha.chave, { ...falas.get(linha.chave), ...linha });
  return [...falas.values()].filter((fala) => fala.texto).sort((a, b) => a.at.localeCompare(b.at));
}

export function guardarFalas(arquivo: string, novas: Fala[]): Fala[] {
  const chaves = new Set(lerFalas(arquivo).map((fala) => fala.chave));
  const faltam = novas.filter((fala) => !chaves.has(fala.chave));
  if (faltam.length) {
    const aberto = fs.openSync(arquivo, "a");
    try {
      fs.writeSync(aberto, `\n${faltam.map((fala) => JSON.stringify(fala)).join("\n")}\n`);
      fs.fsyncSync(aberto);
    } finally { fs.closeSync(aberto); }
  }
  return lerFalas(arquivo);
}

const junto = (texto: string) => texto.replace(/\s+/g, " ").trim();
const resumoDe = (texto: string) => crypto.createHash("sha1").update(junto(texto)).digest("hex");

export function estadosDaPagina(pasta: string | undefined): (fala: Fala) => { estado?: string; nota?: string } {
  if (!pasta) return () => ({});
  const estados = new Map<string, any>();
  for (const linha of linhas(path.join(pasta, "pedidos.jsonl"))) if (linha.tipo === "estado") estados.set(linha.id, linha);
  const doTerminal = new Map<string, string>();
  try {
    const ditos = JSON.parse(fs.readFileSync(path.join(pasta, "terminal.json"), "utf8")).ditos ?? {};
    for (const [id, dito] of Object.entries<any>(ditos)) doTerminal.set(resumoDe(dito.texto), id);
  } catch { doTerminal.clear(); }
  return (fala) => estados.get(fala.id ?? doTerminal.get(resumoDe(fala.texto)) ?? "") ?? {};
}

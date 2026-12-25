import { execFile } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";
import { chiefFolder, inboxOf, returnOf } from "./lib/crew-chief.ts";

const POLL_MS = Number(process.env.TIME_AVISO_MS || process.env.CREW_AVISO_MS) || 2000;
const RESUMO = "[resumo]";
const ROTINA = "[rotina]";
const LOTE_MS = 15 * 60 * 1000;
const TROCA_MS = 5 * 60 * 1000;

const sessionIdOf = (ctx: any): string | undefined => ctx?.sessionManager?.getSessionId?.();

function takeLines(inbox: string): string[] {
  const taken = `${inbox}.taken`;
  if (!fs.existsSync(inbox)) return [];
  fs.renameSync(inbox, taken);
  return fs.readFileSync(taken, "utf8").split(/\r?\n/).filter((line) => line.trim());
}

function finish(files: string[], delivered: boolean) {
  for (const file of files) {
    const taken = `${file}.taken`;
    if (!fs.existsSync(taken)) continue;
    if (!delivered) fs.appendFileSync(file, fs.readFileSync(taken));
    fs.rmSync(taken);
  }
}

const prefix = "[time] aviso automático: ";
const urgent = new Set(["spawn_failed", "gone", "maquina_muda", "main_vermelha"]);

function batch(line: string): any[] {
  try { return line.startsWith(prefix + "[{") ? JSON.parse(line.slice(prefix.length)) : []; }
  catch { return []; }
}
const plain = (e: any) => prefix + (e.motivo ? e.motivo + ": " : "") + e.texto;

const readable = (line: string): string[] => batch(line).length ? batch(line).map(plain) : [line];

function append(file: string, items: object[]) {
  const open = fs.openSync(file, "a");
  try {
    fs.writeSync(open, items.map(item => JSON.stringify(item) + "\n").join(""));
    fs.fsyncSync(open);
  } finally { fs.closeSync(open); }
}

function waited(text: string): { at: string; line: string } {
  try { return JSON.parse(text); }
  catch { return { at: new Date(0).toISOString(), line: text }; }
}

function waitingIn(file: string) {
  return fs.existsSync(file) ? fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map(waited) : [];
}

function waitingFor(inbox: string) {
  const waiting = waitingIn(`${inbox}.espera`);
  const due = waiting.length > 0 && Math.abs(Date.now() - Date.parse(waiting[0].at)) >= LOTE_MS;
  return { held: waiting.map(item => item.line), due };
}

function giveBack(inbox: string, notices: string[]) {
  if (notices.length) fs.appendFileSync(inbox, notices.join("\n") + "\n");
}

function hold(inbox: string, lines: string[]) {
  const at = new Date().toISOString();
  append(`${inbox}.espera`, lines.map(line => ({ at, line })));
  append(path.join(path.dirname(inbox), "rotina.jsonl"), lines.flatMap(readable).map(texto => ({ at, texto })));
}

const fromOwnerPage = (line: string) => /^\[(?:mesa|superior)\]/.test(line);
const saidByOwner = (line: string) => /^\[superior\]|^\[mesa\] (\([^)]*\) )?(o dono|resposta do dono) /.test(line);
const reportsError = (line: string) => /^\[mesa\] (\([^)]*\) o dono relatou ERRO|o dono escreveu na página dele \([^)]*\), com ERRO)/.test(line);

function ownerLines(lines: string[]): string {
  const said = lines.filter(saidByOwner);
  return [...said.filter(reportsError), ...said.filter(line => !reportsError(line))].join("\n");
}

type Send = (text: string, triggerTurn?: boolean, deliverAs?: "steer" | "followUp") => Promise<void>;

const needsNow = (line: string) => fromOwnerPage(line) || batch(line).some(e => urgent.has(e.kind));

function splitUrgent(lines: string[]) {
  const keep: string[] = [], now: string[] = [];
  for (const line of lines) {
    const items = batch(line);
    if (!items.length) (fromOwnerPage(line) ? now : keep).push(line);
    const rest = items.filter(e => !urgent.has(e.kind));
    now.push(...items.filter(e => urgent.has(e.kind)).map(plain));
    if (rest.length) keep.push(prefix + JSON.stringify(rest));
  }
  return { keep, now };
}

async function emergencies(inbox: string, send: Send) {
  if (!fs.existsSync(inbox)) return;
  const pending = fs.readFileSync(inbox, "utf8").split(/\r?\n/);
  if (pending.some(saidByOwner)) {
    const lines = takeLines(inbox);
    await send(ownerLines(lines), true, "steer");
    return giveBack(inbox, lines.filter(line => !saidByOwner(line)));
  }
  if (!pending.some(needsNow)) return;
  const { keep, now } = splitUrgent(takeLines(inbox));
  await send(now.join("\n"));
  if (keep.length) fs.appendFileSync(inbox, keep.join("\n") + "\n");
}

function check(folder: string, lines: string[]): Promise<string> {
  const input = lines.join("\n");
  if (!lines.some(line => line.startsWith(prefix + "[{") || line.startsWith("[time] recados"))) return Promise.resolve(input);
  const fallback = () => lines.flatMap(readable).join("\n");
  return new Promise(resolve => {
    const child = execFile("python", ["scripts/crew.py", "entregar-avisos"], { cwd: folder, timeout: 35000 },
      (error, stdout) => resolve(error ? fallback() : stdout.trimEnd()));
    child.stdin!.on("error", () => resolve(fallback())).end(input);
  });
}

export default function (pi: any) {
  let timer: ReturnType<typeof setInterval> | undefined;
  let swapping = 0;
  let swapOn = "";

  const send: Send = async (content, triggerTurn = true, deliverAs = "followUp") => {
    if (content) await pi.sendMessage({ customType: "time", display: false, content }, { deliverAs, triggerTurn });
  };

  const deliverNotices = async (inbox: string, folder: string, notices: string[], idle: () => boolean) => {
    const { held, due } = waitingFor(inbox);
    if (!notices.length && !due) return;
    const content = await check(folder, [...held, ...notices]);
    if (!idle()) return giveBack(inbox, notices);
    if (content.startsWith(ROTINA) && !due) return hold(inbox, notices.filter(line => !held.includes(line)));
    takeLines(`${inbox}.espera`);
    await send(content);
  };

  const deliver = async (inbox: string, comeback: string | undefined, folder: string, idle: () => boolean) => {
    if (!idle()) return emergencies(inbox, send);
    const lines = [...(comeback ? takeLines(comeback) : []), ...takeLines(inbox)];
    await send(ownerLines(lines), true, "steer");
    await send(lines.filter(line => fromOwnerPage(line) && !saidByOwner(line)).join("\n"));
    await send(lines.filter(line => line.startsWith(RESUMO)).join("\n"), false);
    await deliverNotices(inbox, folder, lines.filter(line => !fromOwnerPage(line) && !line.startsWith(RESUMO)), idle);
  };

  pi.on("session_start", async (_event: any, ctx: any) => {
    if (timer) clearInterval(timer);
    timer = undefined;
    const folder = chiefFolder(ctx?.cwd ?? process.cwd());
    if (!folder) return;
    const inbox = inboxOf(folder, sessionIdOf(ctx));
    const comeback = returnOf(folder, sessionIdOf(ctx));
    swapOn = inbox.replace(/inbox$/, "troca.json");
    const files = [...(comeback ? [comeback] : []), `${inbox}.espera`, inbox];
    let running = false;
    timer = setInterval(async () => {
      if (running || Date.now() - swapping < TROCA_MS) return;
      running = true;
      try {
        finish(files, false);
        let delivered = false;
        try {
          await deliver(inbox, comeback, folder, () => ctx.isIdle?.() ?? true);
          delivered = true;
        } finally { finish(files, delivered); }
      } catch {
        return;
      } finally { running = false; }
    }, POLL_MS);
    timer.unref?.();
  });

  pi.on("session_before_compact", async () => { if (fs.existsSync(swapOn)) swapping = Date.now(); });
  for (const end of ["session_compact", "session_compact_failed", "agent_start"]) pi.on(end, async () => { swapping = 0; });

  pi.on("session_shutdown", async () => {
    if (timer) clearInterval(timer);
    timer = undefined;
  });
}

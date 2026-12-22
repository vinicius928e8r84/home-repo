import { execFile } from "node:child_process";
import * as fs from "node:fs";
import { chiefFolder, inboxOf, returnOf } from "./lib/crew-chief.ts";

const POLL_MS = Number(process.env.TIME_AVISO_MS || process.env.CREW_AVISO_MS) || 2000;
const RESUMO = "[resumo]";

const sessionIdOf = (ctx: any): string | undefined => ctx?.sessionManager?.getSessionId?.();

function takeLines(inbox: string): string[] {
  const taken = `${inbox}.taken`;
  try {
    fs.renameSync(inbox, taken);
  } catch {
    return [];
  }
  const lines = fs.readFileSync(taken, "utf8").split(/\r?\n/).filter((line) => line.trim());
  fs.rmSync(taken, { force: true });
  return lines;
}

const prefix = "[time] aviso automático: ";
const urgent = new Set(["spawn_failed", "gone", "maquina_muda", "main_vermelha"]);

function batch(line: string): any[] {
  try { return line.startsWith(prefix + "[{") ? JSON.parse(line.slice(prefix.length)) : []; }
  catch { return []; }
}
const plain = (e: any) => prefix + (e.motivo ? e.motivo + ": " : "") + e.texto;

function emergencies(inbox: string): string[] {
  if (!fs.existsSync(inbox)) return [];
  const pending = fs.readFileSync(inbox, "utf8").split(/\r?\n/).flatMap(batch);
  if (!pending.some(e => urgent.has(e.kind))) return [];
  const keep = [], now = [];
  for (const line of takeLines(inbox)) {
    const items = batch(line);
    if (!items.length) keep.push(line);
    const rest = items.filter(e => !urgent.has(e.kind));
    now.push(...items.filter(e => urgent.has(e.kind)).map(plain));
    if (rest.length) keep.push(prefix + JSON.stringify(rest));
  }
  if (keep.length) fs.appendFileSync(inbox, keep.join("\n") + "\n");
  return now;
}

function check(folder: string, lines: string[]): Promise<string> {
  const input = lines.join("\n");
  if (!lines.some(line => line.startsWith(prefix + "[{"))) return Promise.resolve(input);
  const fallback = () => lines.flatMap(line => batch(line).length ? batch(line).map(plain) : [line]).join("\n");
  return new Promise(resolve => {
    const child = execFile("python", ["scripts/crew.py", "entregar-avisos"], { cwd: folder, timeout: 35000 },
      (error, stdout) => resolve(error ? fallback() : stdout.trimEnd()));
    child.stdin!.on("error", () => resolve(fallback())).end(input);
  });
}

export default function (pi: any) {
  let timer: ReturnType<typeof setInterval> | undefined;

  const send = async (inbox: string, lines: string[], triggerTurn: boolean, content = lines.join("\n")) => {
    if (lines.length === 0) return;
    try {
      await pi.sendMessage({ customType: "time", display: false, content }, { deliverAs: "followUp", triggerTurn });
    } catch {
      fs.appendFileSync(inbox, lines.join("\n") + "\n");
    }
  };

  const deliver = async (inbox: string, comeback: string | undefined, folder: string, idle: () => boolean) => {
    if (!idle()) return send(inbox, emergencies(inbox), true);
    const lines = [...(comeback ? takeLines(comeback) : []), ...takeLines(inbox)];
    await send(inbox, lines.filter((line) => line.startsWith(RESUMO)), false);
    const notices = lines.filter(line => !line.startsWith(RESUMO));
    if (!notices.length) return;
    const content = await check(folder, notices);
    if (!idle()) fs.appendFileSync(inbox, notices.join("\n") + "\n");
    else if (content) await send(inbox, notices, true, content);
  };

  pi.on("session_start", async (_event: any, ctx: any) => {
    if (timer) clearInterval(timer);
    timer = undefined;
    const folder = chiefFolder(ctx?.cwd ?? process.cwd());
    if (!folder) return;
    const inbox = inboxOf(folder, sessionIdOf(ctx));
    const comeback = returnOf(folder, sessionIdOf(ctx));
    let running = false;
    timer = setInterval(async () => {
      if (running) return;
      running = true;
      try { await deliver(inbox, comeback, folder, () => ctx.isIdle?.() ?? true); }
      finally { running = false; }
    }, POLL_MS);
    timer.unref?.();
  });

  pi.on("session_shutdown", async () => {
    if (timer) clearInterval(timer);
    timer = undefined;
  });
}

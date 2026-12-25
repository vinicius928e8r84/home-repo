import { execFile } from "node:child_process";
import * as fs from "node:fs";
import { chiefFolder, inboxOf, returnOf } from "./lib/crew-chief.ts";

const POLL_MS = Number(process.env.TIME_AVISO_MS || process.env.CREW_AVISO_MS) || 2000;
const RESUMO = "[resumo]";
const CALM = "[sem pressa]";
const CALM_NOTE = " avisa o chief: sem pressa:";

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

const owner = (line: string) => line.startsWith("[mesa]");

async function emergencies(inbox: string, send: (text: string) => Promise<void>) {
  if (!fs.existsSync(inbox)) return;
  const pending = fs.readFileSync(inbox, "utf8").split(/\r?\n/);
  if (!pending.some(line => owner(line) || batch(line).some(e => urgent.has(e.kind)))) return;
  const keep = [], now = [];
  for (const line of takeLines(inbox)) {
    const items = batch(line);
    if (!items.length) (owner(line) ? now : keep).push(line);
    const rest = items.filter(e => !urgent.has(e.kind));
    now.push(...items.filter(e => urgent.has(e.kind)).map(plain));
    if (rest.length) keep.push(prefix + JSON.stringify(rest));
  }
  await send(now.join("\n"));
  if (keep.length) fs.appendFileSync(inbox, keep.join("\n") + "\n");
}

function check(folder: string, lines: string[]): Promise<string> {
  const input = lines.join("\n");
  if (!lines.some(line => line.startsWith(prefix + "[{") || line.toLowerCase().includes(CALM_NOTE))) return Promise.resolve(input);
  const fallback = () => lines.flatMap(line => batch(line).length ? batch(line).map(plain) : [line]).join("\n");
  return new Promise(resolve => {
    const child = execFile("python", ["scripts/crew.py", "entregar-avisos"], { cwd: folder, timeout: 35000 },
      (error, stdout) => resolve(error ? fallback() : stdout.trimEnd()));
    child.stdin!.on("error", () => resolve(fallback())).end(input);
  });
}

export default function (pi: any) {
  let timer: ReturnType<typeof setInterval> | undefined;

  const send = async (content: string, triggerTurn = true) => {
    if (content) await pi.sendMessage({ customType: "time", display: false, content }, { deliverAs: "followUp", triggerTurn });
  };

  const deliver = async (inbox: string, comeback: string | undefined, folder: string, idle: () => boolean) => {
    if (!idle()) return emergencies(inbox, send);
    const lines = [...(comeback ? takeLines(comeback) : []), ...takeLines(inbox)];
    await send(lines.filter(owner).join("\n"));
    await send(lines.filter(line => line.startsWith(RESUMO)).join("\n"), false);
    const notices = lines.filter(line => !owner(line) && !line.startsWith(RESUMO));
    if (!notices.length) return;
    const content = await check(folder, notices);
    if (!idle()) fs.appendFileSync(inbox, notices.join("\n") + "\n");
    else await send(content, !content.startsWith(CALM));
  };

  pi.on("session_start", async (_event: any, ctx: any) => {
    if (timer) clearInterval(timer);
    timer = undefined;
    const folder = chiefFolder(ctx?.cwd ?? process.cwd());
    if (!folder) return;
    const inbox = inboxOf(folder, sessionIdOf(ctx));
    const comeback = returnOf(folder, sessionIdOf(ctx));
    const files = comeback ? [comeback, inbox] : [inbox];
    let running = false;
    timer = setInterval(async () => {
      if (running) return;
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

  pi.on("session_shutdown", async () => {
    if (timer) clearInterval(timer);
    timer = undefined;
  });
}

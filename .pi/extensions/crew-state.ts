import { execFile } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";
import { CHIEF_SESSION, chiefDir } from "./lib/crew-chief.ts";
import { encurtarResultado, limparSaidas } from "./lib/crew-saida.ts";
import { recusarVarredura } from "./lib/crew-varredura.ts";

function isHomeRepo(cwd: string): boolean {
  return fs.existsSync(path.join(cwd, "scripts", "crew.py"));
}

function withoutBreakingTheSession(action: () => void): void {
  try {
    action();
  } catch {
    return;
  }
}

const BEAT_MS = 30000;

type Outcome = { type: string; message: string } | null;

function outcomeOf(message: any): Outcome {
  const type = message?.stopReason;
  if (type !== "error" && type !== "aborted") return null;
  return { type, message: String(message.errorMessage ?? "") };
}

function isOwnConversation(ctx: any): boolean {
  return ctx?.mode === undefined || ctx.mode === "tui";
}

function replaceFile(target: string, text: string): void {
  fs.mkdirSync(path.dirname(target), { recursive: true });
  const temp = `${target}.${process.pid}.tmp`;
  try {
    const fd = fs.openSync(temp, "w");
    try {
      fs.writeSync(fd, text);
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    fs.renameSync(temp, target);
  } catch (error) {
    fs.rmSync(temp, { force: true });
    throw error;
  }
}

const estadoDoAgente = () => process.env.TIME_STATE_FILE || process.env.CREW_STATE_FILE;

function locate(cwd: string, pane: string | undefined, sessionId: string | undefined): { file?: string; name?: string } {
  const file = estadoDoAgente();
  if (file) return { file, name: process.env.TIME_AGENT_NAME || process.env.CREW_AGENT_NAME };
  if (!pane || !isHomeRepo(cwd) || sessionId !== CHIEF_SESSION) return {};
  return { file: path.join(chiefDir(cwd), "chief.json"), name: "chief" };
}

function createRecord(pane: string | undefined) {
  let file: string | undefined;
  const body = { state: "idle", turns: 0, at: "", pane: pane ?? null, pid: process.pid, outcome: null as Outcome, beat: "", sessoes: process.env.PI_CODING_AGENT_SESSION_DIR ?? null, agente: process.env.PI_CODING_AGENT_DIR ?? null };
  const save = () => {
    if (!file) return;
    try {
      replaceFile(file, JSON.stringify(body));
    } catch {
      return;
    }
  };
  return {
    open(target: string | undefined) {
      file = target;
    },
    state(state: string, turns: number) {
      body.state = state;
      body.turns = turns;
      body.at = body.beat = new Date().toISOString();
      save();
    },
    turnEnd(message: any) {
      body.outcome = outcomeOf(message);
      save();
    },
    beat() {
      body.beat = new Date().toISOString();
      save();
    },
  };
}

function startBeat(tick: () => void): () => void {
  const timer = setInterval(tick, BEAT_MS);
  timer.unref?.();
  return () => clearInterval(timer);
}

export default function (pi: any) {
  const pane = process.env.HERDR_ENV === "1" ? process.env.HERDR_PANE_ID : undefined;
  let file: string | undefined;
  let name: string | undefined;
  let named = false;
  let turns = 0;
  let inert = false;
  let stopBeat: (() => void) | undefined;
  const record = createRecord(pane);

  const herdr = (args: string[], done?: () => void) => {
    withoutBreakingTheSession(() => {
      execFile(process.env.TIME_HERDR_BIN || process.env.CREW_HERDR_BIN || "herdr", args, { windowsHide: true }, () => done?.());
    });
  };

  const write = (state: "idle" | "working" | "gone") => {
    if (inert) return;
    record.state(state, turns);
    if (!pane || !name) return;
    if (state === "gone") {
      herdr(["pane", "release-agent", pane, "--source", "crew", "--agent", "pi"]);
      return;
    }
    herdr(["pane", "report-agent", pane, "--source", "crew", "--agent", "pi", "--state", state], () => {
      if (named) return;
      named = true;
      herdr(["agent", "rename", pane, name!]);
    });
  };

  pi.on("session_start", async (_event: any, ctx: any) => {
    if (!isOwnConversation(ctx)) {
      inert = true;
      return;
    }
    ({ file, name } = locate(ctx?.cwd ?? process.cwd(), pane, ctx?.sessionManager?.getSessionId?.()));
    record.open(file);
    write("idle");
    if (!file) return;
    stopBeat = startBeat(() => record.beat());
    withoutBreakingTheSession(limparSaidas);
  });
  pi.on("tool_call", async (event: any) => (file || estadoDoAgente() ? recusarVarredura(event) : undefined));
  pi.on("tool_result", async (event: any) => (file ? encurtarResultado(event) : undefined));
  pi.on("turn_end", async (event: any) => {
    if (!inert) record.turnEnd(event?.message);
  });
  pi.on("agent_start", async () => write("working"));
  pi.on("agent_settled", async () => {
    turns += 1;
    write("idle");
  });
  pi.on("session_shutdown", async () => {
    stopBeat?.();
    write("gone");
  });
}

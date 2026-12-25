import * as fs from "node:fs";
import * as path from "node:path";

export const CHIEF_SESSION = "chief";
const CHIEFS = new Set([CHIEF_SESSION, "chief-pm", "chief-conteudo"]);

export function chiefName(sessionId: string | undefined): string | undefined {
  return sessionId && CHIEFS.has(sessionId) ? sessionId : undefined;
}

export function chiefFolder(here: string): string | undefined {
  const chief = process.env.HERDR_ENV === "1" && process.env.HERDR_PANE_ID && !process.env.TIME_STATE_FILE && !process.env.CREW_STATE_FILE;
  return chief && fs.existsSync(path.join(here, "scripts", "crew.py")) ? here : undefined;
}

export function stateFolder(folder: string): string {
  const time = path.join(folder, "state", "time");
  return fs.statSync(time, { throwIfNoEntry: false })?.isDirectory() ? time : path.join(folder, "state", "crew");
}

export function chiefDir(folder: string): string {
  return path.join(process.env.TIME_STATE_DIR || process.env.CREW_STATE_DIR || stateFolder(folder), "_chief");
}

export function inboxOf(folder: string, sessionId: string | undefined): string {
  const name = chiefName(sessionId) ?? process.env.HERDR_PANE_ID!.replace(/[^A-Za-z0-9_-]/g, "_");
  return path.join(chiefDir(folder), `${name}.inbox`);
}

export function returnOf(folder: string, sessionId: string | undefined): string | undefined {
  return sessionId === CHIEF_SESSION ? path.join(chiefDir(folder), "chief.volta") : undefined;
}

import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

const LIMITE = 10000;
const COMECO = 5000;
const FIM = 3000;
const RODAPE_DO_PI = /\n\n\[Showing [^\n]*(?:Full output: ([^\n]+)|Could not save the full output: [^\n]*)\]\n\nCommand (?:timed out after|aborted|terminated without an exit code)[^\n]*$/;
const GUARDA_MS = 2 * 24 * 60 * 60 * 1000;

const pastaDasSaidas = () => path.join(os.tmpdir(), `crew-saidas-${os.userInfo().username}`);

export function limparSaidas(agora = Date.now()): void {
  const pasta = pastaDasSaidas();
  if (!fs.existsSync(pasta)) return;
  for (const nome of fs.readdirSync(pasta)) {
    const arquivo = path.join(pasta, nome);
    const visto = fs.statSync(arquivo, { throwIfNoEntry: false });
    if (visto?.isFile() && agora - visto.mtimeMs > GUARDA_MS) fs.rmSync(arquivo, { force: true });
  }
}

function guardar(texto: string): string {
  const pasta = pastaDasSaidas();
  fs.mkdirSync(pasta, { recursive: true, mode: 0o700 });
  if (process.getuid && fs.lstatSync(pasta).uid !== process.getuid()) throw new Error("pasta de outro dono");
  if (process.getuid) fs.chmodSync(pasta, 0o700);
  const arquivo = path.join(pasta, `${Date.now()}-${process.pid}-${Math.random().toString(36).slice(2, 8)}.txt`);
  fs.writeFileSync(arquivo, texto, { mode: 0o600, flag: "wx" });
  return arquivo;
}

const inteiro = (texto: string) => texto.replace(/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/g, "");

function comecoDe(texto: string): string {
  const pedaco = texto.slice(0, COMECO);
  const quebra = pedaco.lastIndexOf("\n");
  return inteiro(quebra > COMECO / 2 ? pedaco.slice(0, quebra) : pedaco);
}

function fimDe(texto: string): string {
  const pedaco = texto.slice(-FIM);
  const quebra = pedaco.indexOf("\n");
  return inteiro(quebra >= 0 && quebra < FIM / 2 ? pedaco.slice(quebra + 1) : pedaco);
}

function primeirasLetras(arquivo: string): string {
  const aberto = fs.openSync(arquivo, "r");
  try {
    const bytes = Buffer.alloc(COMECO * 4);
    return bytes.toString("utf8", 0, fs.readSync(aberto, bytes, 0, bytes.length, 0));
  } finally {
    fs.closeSync(aberto);
  }
}

function encurtarCortadaPeloPi(texto: string, inteira?: string): string {
  if (!inteira) throw new Error("o Pi não guardou a inteira");
  const aviso = `[SAÍDA CORTADA: aqui só o começo e o fim. Inteira em ${inteira}: procure com grep ou abra só o trecho com read.]`;
  return `${comecoDe(primeirasLetras(inteira))}\n\n${aviso}\n\n${fimDe(texto)}`;
}

function cortadaPeloPi(texto: string, { details, isError }: any): { inteira?: string } | undefined {
  if (details?.truncation?.truncated) return { inteira: details.fullOutputPath };
  const rodape = isError ? RODAPE_DO_PI.exec(texto) : null;
  return rodape ? { inteira: rodape[1] } : undefined;
}

function encurtar(texto: string, evento: any): string {
  const cortada = cortadaPeloPi(texto, evento);
  if (cortada) return encurtarCortadaPeloPi(texto, cortada.inteira);
  const [comeco, fim] = [comecoDe(texto), fimDe(texto)];
  const faltam = texto.length - comeco.length - fim.length;
  const aviso = `[SAÍDA CORTADA: faltam aqui ${faltam} de ${texto.length} letras, do meio. Inteira em ${guardar(texto)} (fica pelo menos 2 dias): procure com grep ou abra só o trecho com read.]`;
  return `${comeco}\n\n${aviso}\n\n${fim}`;
}

export function encurtarResultado(evento: any): { content: any[] } | undefined {
  if (evento?.toolName !== "bash" || evento.parentToolCallId || !Array.isArray(evento.content)) return undefined;
  const longa = (parte: any) => parte?.type === "text" && parte.text.length > LIMITE;
  if (!evento.content.some(longa)) return undefined;
  try {
    return { content: evento.content.map((parte: any) => (longa(parte) ? { ...parte, text: encurtar(parte.text, evento) } : parte)) };
  } catch {
    return undefined;
  }
}

const { AudioContext, MediaRecorder, Blob, fetch, navigator, performance } = globalThis;

const RAMPA_S = 0.012;
const ATRASO_S = 0.03;
const TAMANHO_DA_JANELA = 1024;

let contexto = null;
let saida = null;
let entrada = null;
let fonte = null;
let fluxo = null;
let gravador = null;
let vez = 0;
let agora = null;
const buffers = new Map();
export const toques = [];

function ligar() {
  if (!contexto) {
    contexto = new AudioContext();
    saida = contexto.createAnalyser();
    saida.fftSize = TAMANHO_DA_JANELA;
    saida.connect(contexto.destination);
  }
  if (contexto.state === 'suspended') contexto.resume();
  return contexto;
}

async function baixar(url) {
  const resposta = await fetch(url);
  if (!resposta.ok) throw new Error(`o áudio não veio (${resposta.status})`);
  return ligar().decodeAudioData(await resposta.arrayBuffer());
}

export async function carregar(url) {
  if (!buffers.has(url)) buffers.set(url, baixar(url));
  try {
    return await buffers.get(url);
  } catch (erro) {
    buffers.delete(url);
    throw erro;
  }
}

export function parar() {
  vez += 1;
  if (!fonte) return;
  const { no, terminar } = fonte;
  fonte = null;
  agora = null;
  no.onended = null;
  no.stop();
  terminar(false);
}

function envelope(ganho, inicio, duracao) {
  const rampa = Math.min(RAMPA_S, duracao / 4);
  ganho.gain.setValueAtTime(0, inicio);
  ganho.gain.linearRampToValueAtTime(1, inicio + rampa);
  ganho.gain.setValueAtTime(1, inicio + duracao - rampa);
  ganho.gain.linearRampToValueAtTime(0, inicio + duracao);
}

function disparar(buffer, trecho, toque) {
  const c = ligar();
  const no = c.createBufferSource();
  const ganho = c.createGain();
  const inicio = c.currentTime + ATRASO_S;
  no.buffer = buffer;
  envelope(ganho, inicio, trecho.ate - trecho.de);
  no.connect(ganho).connect(saida);
  no.start(inicio, trecho.de, trecho.ate - trecho.de);
  agora = { inicio, de: trecho.de, ate: trecho.ate };
  return new Promise(resolver => {
    fonte = { no, terminar: resolver };
    no.onended = () => {
      fonte = null;
      agora = null;
      toque.terminou = true;
      toque.durou_s = (performance.now() - toque.quando) / 1000;
      toque.soou_s = c.currentTime - inicio;
      resolver(true);
    };
  });
}

export async function tocar(url, de, ate) {
  parar();
  const minha = vez;
  const buffer = await carregar(url);
  if (minha !== vez) return false;
  const trecho = { de: Math.max(0, de ?? 0), ate: Math.min(buffer.duration, ate ?? buffer.duration) };
  if (trecho.ate - trecho.de <= 0) return false;
  const toque = { url, ...trecho, quando: performance.now(), terminou: false };
  toques.push(toque);
  return disparar(buffer, trecho, toque);
}

export function posicao() {
  if (!agora || !contexto) return null;
  const t = agora.de + (contexto.currentTime - agora.inicio);
  return Math.min(Math.max(t, agora.de), agora.ate);
}

function nivelDe(analisador) {
  if (!analisador) return 0;
  const amostras = new Float32Array(analisador.fftSize);
  analisador.getFloatTimeDomainData(amostras);
  let soma = 0;
  for (const a of amostras) soma += a * a;
  return Math.sqrt(soma / amostras.length);
}

export const nivelDaSaida = () => nivelDe(saida);
export const nivelDoMicrofone = () => nivelDe(entrada);

async function microfone() {
  if (fluxo) return fluxo;
  fluxo = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
  });
  entrada = ligar().createAnalyser();
  entrada.fftSize = TAMANHO_DA_JANELA;
  ligar().createMediaStreamSource(fluxo).connect(entrada);
  return fluxo;
}

export async function gravar() {
  parar();
  const pedacos = [];
  const novo = new MediaRecorder(await microfone(), { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 96000 });
  novo.ondataavailable = evento => {
    if (evento.data.size) pedacos.push(evento.data);
  };
  novo.start();
  gravador = { novo, pedacos, desde: performance.now() };
}

export function pararDeGravar() {
  if (!gravador) return Promise.resolve(null);
  const { novo, pedacos, desde } = gravador;
  gravador = null;
  return new Promise(resolver => {
    novo.onstop = () => resolver({ blob: new Blob(pedacos, { type: 'audio/webm' }), segundos: (performance.now() - desde) / 1000 });
    novo.stop();
  });
}

export const gravando = () => gravador !== null;

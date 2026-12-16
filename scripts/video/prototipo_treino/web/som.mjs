const { AudioContext, MediaRecorder, Blob, fetch, navigator, performance } = globalThis;

const RAMPA_S = 0.012;
const ATRASO_S = 0.03;
const TAMANHO_DA_JANELA = 1024;
const LADO = { modelo: -1, voce: 1 };
const CANAIS = Object.keys(LADO);

let contexto = null;
let barra = null;
let entrada = null;
let fluxo = null;
let gravador = null;
let grupo = null;
let vez = 0;
const medidores = {};
const canais = {};
const buffers = new Map();
export const toques = [];
export const mistura = { modelo: 1, voce: 1, separar: false };

function medidor(origem) {
  const no = contexto.createAnalyser();
  no.fftSize = TAMANHO_DA_JANELA;
  origem.connect(no);
  return no;
}

function montar() {
  contexto = new AudioContext();
  barra = contexto.createGain();
  barra.connect(contexto.destination);
  medidores.saida = medidor(barra);
  const ouvidos = contexto.createChannelSplitter(2);
  barra.connect(ouvidos);
  ['esquerda', 'direita'].forEach((nome, lado) => {
    medidores[nome] = contexto.createAnalyser();
    medidores[nome].fftSize = TAMANHO_DA_JANELA;
    ouvidos.connect(medidores[nome], lado);
  });
  for (const canal of CANAIS) {
    const ganho = contexto.createGain();
    const lado = contexto.createStereoPanner();
    ganho.connect(lado).connect(barra);
    medidores[canal] = medidor(ganho);
    canais[canal] = { ganho, lado };
  }
}

function ligar() {
  if (!contexto) montar();
  if (contexto.state === 'suspended') contexto.resume();
  return contexto;
}

function aplicar(juntos) {
  for (const canal of CANAIS) {
    canais[canal].ganho.gain.value = juntos ? mistura[canal] : 1;
    canais[canal].lado.pan.value = juntos && mistura.separar ? LADO[canal] : 0;
  }
}

export function misturar(nova) {
  Object.assign(mistura, nova);
  if (contexto && grupo) aplicar(grupo.juntos);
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
  if (!grupo) return;
  const { nos, terminar } = grupo;
  grupo = null;
  for (const { no } of nos) {
    no.onended = null;
    no.stop();
  }
  terminar(false);
}

function envelope(ganho, inicio, duracao) {
  const rampa = Math.min(RAMPA_S, duracao / 4);
  ganho.gain.setValueAtTime(0, inicio);
  ganho.gain.linearRampToValueAtTime(1, inicio + rampa);
  ganho.gain.setValueAtTime(1, inicio + duracao - rampa);
  ganho.gain.linearRampToValueAtTime(0, inicio + duracao);
}

function soar(faixa, zero) {
  const no = contexto.createBufferSource();
  const ganho = contexto.createGain();
  const comeco = zero + faixa.atraso;
  no.buffer = faixa.buffer;
  envelope(ganho, comeco, faixa.ate - faixa.de);
  no.connect(ganho).connect(canais[faixa.canal].ganho);
  no.start(comeco, faixa.de, faixa.ate - faixa.de);
  const toque = {
    url: faixa.url, canal: faixa.canal, de: faixa.de, ate: faixa.ate, ancora: faixa.ancora ?? null, comeco,
    juntos: faixa.juntos, quando: performance.now(), terminou: false,
  };
  toques.push(toque);
  return { no, toque, canal: faixa.canal, de: faixa.de, ate: faixa.ate, comeco };
}

function acabou(soando, meu) {
  Object.assign(soando.toque, {
    terminou: true, durou_s: (performance.now() - soando.toque.quando) / 1000, soou_s: contexto.currentTime - soando.comeco,
  });
  if (grupo !== meu) return;
  meu.faltam -= 1;
  if (meu.faltam > 0) return;
  grupo = null;
  meu.terminar(true);
}

function disparar(faixas, juntos) {
  const zero = ligar().currentTime + ATRASO_S;
  aplicar(juntos);
  return new Promise(terminar => {
    const nos = faixas.map(faixa => soar({ ...faixa, juntos }, zero));
    const meu = { nos, terminar, juntos, faltam: nos.length };
    grupo = meu;
    for (const soando of nos) soando.no.onended = () => acabou(soando, meu);
  });
}

function aparar(faixa, buffer) {
  const de = Math.max(0, faixa.de ?? 0);
  return { ...faixa, buffer, de, ate: Math.min(buffer.duration, faixa.ate ?? buffer.duration), atraso: faixa.atraso ?? 0 };
}

export async function tocar(faixas, juntos = false) {
  parar();
  const minha = vez;
  const prontos = await Promise.all(faixas.map(faixa => carregar(faixa.url)));
  if (minha !== vez) return false;
  const aparadas = faixas.map((faixa, k) => aparar(faixa, prontos[k])).filter(faixa => faixa.ate - faixa.de > 0);
  return aparadas.length ? disparar(aparadas, juntos) : false;
}

export function posicoes() {
  const achadas = {};
  if (!grupo) return achadas;
  for (const { canal, de, ate, comeco } of grupo.nos) {
    const t = de + (contexto.currentTime - comeco);
    if (t >= de && t <= ate) achadas[canal] = t;
  }
  return achadas;
}

export function nivel(nome) {
  const analisador = nome === 'microfone' ? entrada : medidores[nome];
  if (!analisador) return 0;
  const amostras = new Float32Array(analisador.fftSize);
  analisador.getFloatTimeDomainData(amostras);
  let soma = 0;
  for (const a of amostras) soma += a * a;
  return Math.sqrt(soma / amostras.length);
}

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

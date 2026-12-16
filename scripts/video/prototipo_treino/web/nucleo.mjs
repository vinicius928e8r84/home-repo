import * as som from './som.mjs';

const { fetch, URL, location, history, setTimeout, performance } = globalThis;

const PALAVRAS_MAXIMAS = 3;
const GRAVACAO_MINIMA_S = 0.4;
const INTERVALO_MS = 700;
const FOLGA_DA_VOZ_S = 0.2;

export const estado = {
  dados: null, frases: [], porId: new Map(), atual: null, selecao: null, tentativas: [], fixada: null,
  pendentes: [], tocando: null, gravando: null, aviso: '',
};
const ouvintes = new Set();

export const assinar = ouvinte => ouvintes.add(ouvinte);
export const avisar = () => ouvintes.forEach(ouvinte => ouvinte(estado));

function achatar(dados) {
  const frases = [];
  for (const cena of dados.cenas) {
    for (const ponto of cena.pontos) {
      for (const frase of ponto.frases) frases.push({ ...frase, cena, ponto, ordem: frases.length });
    }
  }
  return frases;
}

async function ler(url) {
  const resposta = await fetch(url);
  if (!resposta.ok) throw new Error(`${url}: ${resposta.status}`);
  return resposta.json();
}

export async function iniciar() {
  estado.dados = await ler('/dados.json');
  estado.frases = achatar(estado.dados);
  estado.porId = new Map(estado.frases.map(f => [f.id, f]));
  estado.tentativas = (await ler('/api/tentativas')).filter(t => estado.porId.has(t.frase));
  const pedida = new URL(location.href).searchParams.get('f');
  estado.atual = estado.porId.has(pedida) ? pedida : estado.frases[0].id;
  avisar();
}

export const frase = () => estado.porId.get(estado.atual);
export const doPonto = () => frase().ponto.frases.map(f => estado.porId.get(f.id));
export const faixa = () => estado.selecao ?? { de: 0, ate: frase().palavras.length };
export const inteira = () => estado.selecao === null;
export const tentativasDaFrase = (id = estado.atual) => estado.tentativas.filter(t => t.frase === id);

function daFaixa(item, alvo) {
  return item.frase === estado.atual && item.de === alvo.de && item.ate === alvo.ate;
}

export const tentativasDaFaixa = () => estado.tentativas.filter(t => daFaixa(t, faixa()));
export const pendente = () => estado.pendentes.find(p => daFaixa(p, faixa())) ?? null;

export function tentativaAtual() {
  if (estado.fixada && daFaixa(estado.fixada, faixa())) return estado.fixada;
  return tentativasDaFaixa().at(-1) ?? null;
}

function guardarNoEndereco() {
  const url = new URL(location.href);
  url.searchParams.set('f', estado.atual);
  history.replaceState(null, '', url);
}

export function irPara(id, manterSom = false) {
  if (!estado.porId.has(id) || estado.gravando) return;
  if (!manterSom) pararSom();
  Object.assign(estado, { atual: id, selecao: null, fixada: null, aviso: '' });
  guardarNoEndereco();
  avisar();
}

export function passo(direcao) {
  const proxima = estado.frases[frase().ordem + direcao];
  if (proxima) irPara(proxima.id);
}

export function selecionar(a, b) {
  if (estado.gravando) return;
  const de = Math.min(a, b);
  const ate = Math.min(Math.max(a, b) + 1, de + PALAVRAS_MAXIMAS);
  if (estado.selecao && estado.selecao.de === de && estado.selecao.ate === ate) return;
  Object.assign(estado, { selecao: { de, ate }, fixada: null });
  avisar();
}

export function limparSelecao() {
  if (estado.selecao === null || estado.gravando) return;
  Object.assign(estado, { selecao: null, fixada: null });
  avisar();
}

export function fixar(id) {
  const tentativa = estado.tentativas.find(t => t.id === id);
  if (!tentativa || estado.gravando) return;
  const todas = tentativa.de === 0 && tentativa.ate === estado.porId.get(tentativa.frase).palavras.length;
  const selecao = todas ? null : { de: tentativa.de, ate: tentativa.ate };
  Object.assign(estado, { atual: tentativa.frase, selecao, fixada: tentativa });
  avisar();
}

export function pararSom() {
  som.parar();
  if (estado.tocando) {
    estado.tocando = null;
    avisar();
  }
}

function falhar(erro) {
  Object.assign(estado, { tocando: null, gravando: null, aviso: String(erro.message ?? erro) });
  avisar();
  return false;
}

async function tocarTrecho(marca, url, trecho) {
  estado.tocando = marca;
  avisar();
  try {
    const inteiro = await som.tocar(url, trecho.inicio, trecho.fim);
    if (estado.tocando === marca) {
      estado.tocando = null;
      avisar();
    }
    return inteiro;
  } catch (erro) {
    return falhar(erro);
  }
}

export function ouvirModelo() {
  if (estado.gravando) return Promise.resolve(false);
  const alvo = frase();
  const { de, ate } = faixa();
  const trecho = { inicio: alvo.cortes[de], fim: alvo.cortes[ate] };
  return tocarTrecho({ quem: 'modelo', frase: alvo.id, de, ate, ...trecho }, `/${alvo.audio}`, trecho);
}

export function ouvirVoce() {
  const tentativa = tentativaAtual();
  if (!tentativa || estado.gravando) return Promise.resolve(false);
  const voz = tentativa.contorno;
  const trecho = voz.inicio === null ? {} : { inicio: Math.max(0, voz.inicio - FOLGA_DA_VOZ_S), fim: voz.fim + FOLGA_DA_VOZ_S };
  const marca = { quem: 'voce', frase: tentativa.frase, de: tentativa.de, ate: tentativa.ate, tentativa, ...trecho };
  return tocarTrecho(marca, `/gravacoes/${tentativa.arquivo}`, trecho);
}

export async function ouvirOsDois() {
  if (await ouvirModelo()) await ouvirVoce();
}

export async function ouvirPonto() {
  if (estado.gravando) return;
  const partida = estado.atual;
  for (const alvo of doPonto()) {
    irPara(alvo.id, true);
    if (!(await ouvirModelo())) return;
  }
  irPara(partida, true);
}

export async function alternarGravacao() {
  if (estado.gravando) return terminarGravacao();
  pararSom();
  try {
    await som.gravar();
  } catch (erro) {
    return falhar(new Error(`Sem microfone (${erro.message}).`));
  }
  Object.assign(estado, { gravando: { desde: performance.now() }, aviso: '', fixada: null });
  return avisar();
}

async function terminarGravacao() {
  const gravacao = await som.pararDeGravar();
  estado.gravando = null;
  if (!gravacao || gravacao.segundos < GRAVACAO_MINIMA_S) {
    estado.aviso = 'Gravação curta demais: não enviei.';
    return avisar();
  }
  return enviar(gravacao.blob);
}

const esperar = ms => new Promise(resolver => setTimeout(resolver, ms));

async function acompanhar(item) {
  for (;;) {
    await esperar(INTERVALO_MS);
    const situacao = await ler(`/api/tentativa?id=${item.id}`);
    if (situacao.estado === 'pronto') return situacao.resultado;
    if (situacao.estado === 'erro') throw new Error(situacao.erro);
    Object.assign(item, { previa: situacao.previa ?? null, costuma: situacao.costuma_s ?? null, etapa: situacao.estado });
    avisar();
  }
}

async function enviar(blob) {
  const item = { frase: estado.atual, ...faixa(), desde: performance.now(), previa: null, costuma: null, etapa: 'enviando' };
  estado.pendentes.push(item);
  avisar();
  try {
    const url = `/api/tentativa?frase=${item.frase}&de=${item.de}&ate=${item.ate}`;
    const resposta = await fetch(url, { method: 'POST', body: blob });
    const recibo = await resposta.json();
    if (!resposta.ok) throw new Error(recibo.erro);
    item.id = recibo.id;
    estado.tentativas.push(await acompanhar(item));
  } catch (erro) {
    estado.aviso = `A medida falhou: ${erro.message ?? erro}`;
  }
  estado.pendentes = estado.pendentes.filter(p => p !== item);
  avisar();
}

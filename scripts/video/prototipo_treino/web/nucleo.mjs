import * as som from './som.mjs';

const { fetch, URL, URLSearchParams, location, history, setTimeout, performance, localStorage } = globalThis;

const PALAVRAS_MAXIMAS = 3;
const GRAVACAO_MINIMA_S = 0.4;
const INTERVALO_MS = 700;
const FOLGA_DA_VOZ_S = 0.2;
const FOLGA_DO_RECORTE_S = 0.1;
const ESCOPOS = ['frase', 'ponto'];
const CHAVE_DA_MISTURA = 'treino-mistura';

export const estado = {
  dados: null, frases: [], pontos: [], porId: new Map(), atual: null, escopo: 'frase', selecao: null, tentativas: [], leituras: [],
  fixada: null, pendentes: [], tocando: null, gravando: null, aviso: '', mistura: som.mistura,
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

function trechoDaVoz(inicio, fim, piso = 0, teto = Infinity) {
  if (inicio == null) return null;
  return { de: Math.max(piso, inicio - FOLGA_DA_VOZ_S), ate: Math.min(teto, fim + FOLGA_DA_VOZ_S) };
}

function partesDoPonto(tentativa, ordem) {
  const ouvidas = tentativa.frases.filter(parte => parte.inicio != null);
  return tentativa.frases.map(parte => {
    const k = ouvidas.indexOf(parte);
    const toca = trechoDaVoz(parte.inicio, parte.fim, ouvidas[k - 1]?.fim ?? 0, ouvidas[k + 1]?.inicio);
    return { ...parte, id: `${tentativa.id}/${parte.frase}`, arquivo: tentativa.arquivo, doPonto: tentativa.id, ordem, toca };
  });
}

function leiturasDe(tentativa, ordem) {
  if (tentativa.frases) return partesDoPonto(tentativa, ordem);
  return [{ ...tentativa, ordem, toca: trechoDaVoz(tentativa.contorno.inicio, tentativa.contorno.fim) }];
}

function refazer() {
  estado.leituras = estado.tentativas.flatMap(leiturasDe);
}

function misturaGuardada() {
  try {
    return JSON.parse(localStorage.getItem(CHAVE_DA_MISTURA)) ?? {};
  } catch (erro) {
    return {};
  }
}

export async function iniciar() {
  estado.dados = await ler('/dados.json');
  estado.frases = achatar(estado.dados);
  estado.pontos = estado.dados.cenas.flatMap(cena => cena.pontos);
  estado.porId = new Map(estado.frases.map(f => [f.id, f]));
  const pontos = new Set(estado.pontos.map(ponto => ponto.id));
  estado.tentativas = (await ler('/api/tentativas')).filter(t => estado.porId.has(t.frase) || pontos.has(t.ponto));
  refazer();
  const pedido = new URL(location.href).searchParams;
  estado.atual = estado.porId.has(pedido.get('f')) ? pedido.get('f') : estado.frases[0].id;
  estado.escopo = ESCOPOS.includes(pedido.get('e')) ? pedido.get('e') : 'frase';
  som.misturar(misturaGuardada());
  avisar();
}

export const frase = () => estado.porId.get(estado.atual);
export const doPonto = () => frase().ponto.frases.map(f => estado.porId.get(f.id));
export const emPonto = () => estado.escopo === 'ponto';
export const inteira = () => estado.selecao === null;
export const pontoInteiro = () => emPonto() && inteira();
export const linhas = () => (emPonto() ? doPonto() : [frase()]);
export const alvos = () => (pontoInteiro() ? doPonto() : [frase()]);
export const faixaDe = alvo => (alvo.id === estado.atual && estado.selecao) || { de: 0, ate: alvo.palavras.length };
export const faixa = () => faixaDe(frase());
export const tentativasDoPonto = () => estado.tentativas.filter(t => t.ponto === frase().ponto.id);

function cobre(leitura, alvo, pedida) {
  if (leitura.frase !== alvo.id) return false;
  const exata = leitura.de === pedida.de && leitura.ate === pedida.ate;
  return exata || (leitura.de === 0 && leitura.ate === alvo.palavras.length);
}

export const candidatas = alvo => estado.leituras.filter(leitura => cobre(leitura, alvo, faixaDe(alvo)));

function recortar(leitura, pedida) {
  if (leitura.de === pedida.de && leitura.ate === pedida.ate) return leitura;
  const palavras = leitura.palavras.slice(pedida.de, pedida.ate);
  const ouvidas = palavras.filter(p => p.inicio != null);
  const toca = ouvidas.length
    ? { de: Math.max(0, ouvidas[0].inicio - FOLGA_DO_RECORTE_S), ate: ouvidas.at(-1).fim + FOLGA_DO_RECORTE_S }
    : null;
  const pontos = leitura.contorno.pontos.filter(([t]) => toca && t >= toca.de && t <= toca.ate);
  return {
    ...leitura, ...pedida, palavras, toca, recorte: true, voce: null, modelo: null, semelhanca: null, aviso: null,
    contorno: { ...leitura.contorno, pontos }, pausas: leitura.pausas.filter(i => i >= pedida.de && i < pedida.ate - 1),
  };
}

function doPontoGravado(alvo, lista) {
  if (!emPonto() || (alvo.id === estado.atual && estado.selecao)) return undefined;
  const ultima = tentativasDoPonto().at(-1);
  return ultima && lista.findLast(leitura => leitura.doPonto === ultima.id);
}

export function leituraDe(alvo) {
  const lista = candidatas(alvo);
  const fixada = lista.find(leitura => leitura.id === estado.fixada || leitura.doPonto === estado.fixada);
  const escolhida = fixada ?? doPontoGravado(alvo, lista) ?? lista.at(-1);
  return escolhida ? recortar(escolhida, faixaDe(alvo)) : null;
}

export function opcoes() {
  if (!pontoInteiro()) {
    const ativa = leituraDe(frase())?.id;
    return candidatas(frase()).map(l => ({ id: l.id, ouvido: l.ouvido, doPonto: Boolean(l.doPonto), ativa: l.id === ativa }));
  }
  const lista = tentativasDoPonto();
  const ativa = lista.find(t => t.id === estado.fixada) ?? lista.at(-1);
  return lista.map(t => ({ id: t.id, ouvido: t.ouvido, doPonto: true, ativa: t === ativa }));
}

function daFaixa(item) {
  if (pontoInteiro()) return item.ponto === frase().ponto.id;
  const atual = faixa();
  return item.frase === estado.atual && item.de === atual.de && item.ate === atual.ate;
}

export const pendente = () => estado.pendentes.find(daFaixa) ?? null;

function guardarNoEndereco() {
  const url = new URL(location.href);
  url.searchParams.set('f', estado.atual);
  url.searchParams.set('e', estado.escopo);
  history.replaceState(null, '', url);
}

export function irPara(id, escopo = estado.escopo) {
  if (!estado.porId.has(id) || estado.gravando) return;
  pararSom();
  const fica = estado.porId.get(id).ponto === frase().ponto && escopo === estado.escopo;
  Object.assign(estado, { atual: id, escopo, selecao: null, aviso: '', fixada: fica ? estado.fixada : null });
  guardarNoEndereco();
  avisar();
}

export const alternarEscopo = () => irPara(estado.atual, emPonto() ? 'frase' : 'ponto');

export function passo(direcao) {
  if (!emPonto()) return irPara(estado.frases[frase().ordem + direcao]?.id);
  const vizinho = estado.pontos[estado.pontos.indexOf(frase().ponto) + direcao];
  return irPara(vizinho?.frases[0].id);
}

export function selecionar(id, a, b) {
  if (estado.gravando || !estado.porId.has(id)) return;
  const de = Math.min(a, b);
  const ate = Math.min(Math.max(a, b) + 1, de + PALAVRAS_MAXIMAS);
  const igual = estado.atual === id && estado.selecao && estado.selecao.de === de && estado.selecao.ate === ate;
  if (igual) return;
  Object.assign(estado, { atual: id, selecao: { de, ate } });
  guardarNoEndereco();
  avisar();
}

export function limparSelecao() {
  if (estado.selecao === null || estado.gravando) return;
  estado.selecao = null;
  avisar();
}

export function fixar(id) {
  if (estado.gravando) return;
  estado.fixada = id;
  avisar();
}

export function ajustarMistura(nova) {
  som.misturar(nova);
  try {
    localStorage.setItem(CHAVE_DA_MISTURA, JSON.stringify(som.mistura));
  } catch (erro) {
    return false;
  }
  return true;
}

export function pararSom() {
  som.parar();
  if (estado.tocando) {
    estado.tocando = null;
    avisar();
  }
}

export function falhar(erro) {
  Object.assign(estado, { tocando: null, gravando: null, aviso: String(erro.message ?? erro) });
  avisar();
  return false;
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
  const alvo = pontoInteiro() ? { ponto: frase().ponto.id } : { frase: estado.atual, ...faixa() };
  const item = { ...alvo, desde: performance.now(), previa: null, costuma: null, etapa: 'enviando' };
  estado.pendentes.push(item);
  avisar();
  try {
    const resposta = await fetch(`/api/tentativa?${new URLSearchParams(alvo)}`, { method: 'POST', body: blob });
    const recibo = await resposta.json();
    if (!resposta.ok) throw new Error(recibo.erro);
    item.id = recibo.id;
    estado.tentativas.push(await acompanhar(item));
    refazer();
  } catch (erro) {
    estado.aviso = `A medida falhou: ${erro.message ?? erro}`;
  }
  estado.pendentes = estado.pendentes.filter(p => p !== item);
  avisar();
}

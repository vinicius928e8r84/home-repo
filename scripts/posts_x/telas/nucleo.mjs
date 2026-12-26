const { document, localStorage } = globalThis;
const CHAVE = 'um-por-vez:';
const DIA = 864e5;
const PERTO = 30;
const SEMANA = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];
const ICONES = {
  decidir: '<circle cx="12" cy="12" r="8" stroke-dasharray="4 3.2"/>',
  mudando: '<path d="M5 12a7 7 0 1 0 2.2-5.1M5 4v4h4"/>',
  recusado: '<path d="M7 7l10 10M17 7L7 17"/>',
  marcado: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
  robo: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  mao: '<path d="M4 20l1-5L16 4l4 4L9 19l-5 1Z"/>',
  saiu: '<circle cx="12" cy="12" r="9"/><path d="M8 12.4l2.8 2.8L16.2 9.6"/>',
  falhou: '<path d="M12 4l9 16H3z"/><path d="M12 10v4.5M12 17.2v.3"/>',
  duvida: '<circle cx="12" cy="12" r="9"/><path d="M9.3 9.4a2.8 2.8 0 1 1 3.9 2.6c-.8.4-1.2.9-1.2 1.7M12 16.8v.2"/>',
  feito: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  sem: '<path d="M4 4l16 16M8.5 15.5a5 5 0 0 1 7 0M5 12a10 10 0 0 1 4-2.4M19 12a10 10 0 0 0-6-2.9M12 19h.01"/>',
};

export const $ = (s, r = document) => r.querySelector(s);
export const S = { dados: null, foco: null, semRede: false, trocou: null, ultimo: null, so: null, escolhas: {} };
export const icone = n => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONES[n]}</svg>`;
export const limpo = t => String(t ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');

const NOMES = {
  decidir: 'Para decidir', mudando: 'Sendo refeito', recusado: 'Recusado', marcado: 'Marcado', robo: 'Saindo', mao: 'À mão', saiu: 'Saiu', falhou: 'Falhou', duvida: 'Não sei',
};
export const selo = (estado, texto = NOMES[estado]) => `<span class="selo e-${estado}">${icone(estado)}${texto}</span>`;

const RESPIRO = 400;
let preso = false;
let livre = 0;
let solta;
export function soltar() {
  preso = false;
  livre = globalThis.performance.now() + RESPIRO;
  clearTimeout(solta);
  solta = setTimeout(() => { $('#app').inert = preso; }, RESPIRO);
}
export function prender() {
  preso = true;
  $('#app').inert = true;
}
export function respirar() {
  $('#app').inert = true;
  if (!preso) soltar();
}
document?.addEventListener('click', e => {
  if (e.target.closest('#folha, #aviso') || (!preso && e.timeStamp >= livre)) return;
  livre = Math.max(livre, e.timeStamp + RESPIRO);
  e.stopImmediatePropagation();
  e.preventDefault();
}, true);

export function lembrar(chave, valor) {
  try {
    localStorage.setItem(CHAVE + chave, JSON.stringify(valor));
    return true;
  } catch { return false; }
}
export function lembrado(chave) {
  try { return JSON.parse(localStorage.getItem(CHAVE + chave)); } catch { return null; }
}
export function aparelho() {
  if (!lembrado('aparelho')) lembrar('aparelho', crypto.randomUUID());
  return lembrado('aparelho');
}

function fuso() {
  const [, sinal, h, m] = /([+-])(\d\d):(\d\d)$/.exec(S.dados?.agora ?? '') ?? [null, '+', 0, 0];
  return (sinal === '-' ? -1 : 1) * (Number(h) * 60 + Number(m)) * 6e4;
}
const local = ms => new Date(ms + fuso()).toISOString();
export const hoje = () => local(Date.now()).slice(0, 10);
export const agoraMesmo = () => local(Date.now()).slice(11, 16);
export const horaDoMs = ms => local(ms).slice(11, 16);
export const diaDe = iso => local(Date.parse(iso)).slice(0, 10);
export const horaDe = iso => local(Date.parse(iso)).slice(11, 16);
export const mais = (dia, n) => new Date(Date.parse(dia) + n * DIA).toISOString().slice(0, 10);
export const numero = dia => Number(dia.slice(8));
export const semana = dia => SEMANA[new Date(dia).getUTCDay()];
export const curto = dia => `${semana(dia)} ${numero(dia)}`;
export const nomeDia = dia => ({ '-1': 'ontem', 0: 'hoje', 1: 'amanhã' })[(Date.parse(dia) - Date.parse(hoje())) / DIA] ?? curto(dia);
export const dinheiro = v => `US$ ${v.toFixed(3).replace(/0$/, '').replace('.', ',')}`;

const naFila = p => ['enviando', 'duvida'].includes(p.agenda?.estado);
const saiu = p => p.estado === 'postado' || p.agenda?.estado === 'publicado' || p.robo?.estado === 'saiu';
const quebrou = p => p.agenda?.estado === 'parado' && (p.agenda.no_ar > 0 || p.estado === 'aprovado');
const SITUACOES = [
  ['robo', p => p.robo?.andando],
  ['mao', p => p.postando],
  ['duvida', p => naFila(p) || p.robo?.estado === 'duvida'],
  ['mudando', p => p.estado === 'mudando'],
  ['saiu', saiu],
  ['marcado', p => p.agenda?.estado === 'marcado'],
  ['falhou', quebrou],
];
export const situacao = p => SITUACOES.find(([, vale]) => vale(p))?.[0] ?? 'decidir';

export const posts = () => S.dados?.posts ?? [];
export const post = id => posts().find(p => p.id === id);
export const parado = () => Boolean(S.dados?.automatico.parado);
const noLink = p => !S.so || S.so.includes(p.id);
const peso = p => (p.estado === 'aprovado' ? 0 : 2) + (p.aviso_texto ? 1 : 0);
export const decidir = () => posts().filter(p => situacao(p) === 'decidir' && noLink(p)).sort((a, b) => peso(a) - peso(b));
export const pendentes = () => [...posts().filter(p => situacao(p) === 'falhou' && noLink(p)), ...decidir()];
const PALAVRAS_POR_SEGUNDO = 4;
export function tempoDe(lista) {
  const palavras = p => p.partes.map(t => t.texto).join(' ').split(/\s+/).length;
  const segundos = lista.reduce((soma, p) => soma + Math.round(8 + palavras(p) / PALAVRAS_POR_SEGUNDO), 0);
  return segundos < 60 ? `${segundos} s` : `${Math.round(segundos / 60)} min`;
}
export const ligadosHoje = () => S.dados.caminhos.filter(c => c.pronto && c.id !== 'mao').map(c => c.nome).join(' e ') || 'nenhum';
export const oQueMudou = p => p.mudou.split(/\s*Em português:/)[0];
export const titulo = p => p.partes[0].texto.split('\n')[0];
const PELO = { api: 'pela API', site: 'pelo Robô', pc: 'pelo Agente', mao: 'à mão' };
export const pelo = p => PELO[p.caminho] ?? '';
export const caminhoDe = (p, id = p.caminho) => {
  const c = S.dados.caminhos.find(o => o.id === id);
  const motivo = c && (c.motivo || p.impede?.[id]);
  return motivo ? { ...c, pronto: false, motivo } : c;
};

export function quandoFoi(p) {
  if (p.saiu_em) return { dia: diaDe(p.saiu_em), hora: horaDe(p.saiu_em) };
  return p.agenda ? { dia: p.agenda.dia, hora: p.agenda.hora } : null;
}
export function quando(p) {
  const q = quandoFoi(p);
  return q ? `${nomeDia(q.dia)}, ${q.hora}` : '';
}
const ordem = p => `${situacao(p) === 'saiu' ? 1 : 0}${quandoFoi(p).hora}`;
export const doDia = dia => posts()
  .filter(p => !['mudando', 'decidir'].includes(situacao(p)) && quandoFoi(p)?.dia === dia)
  .sort((a, b) => ordem(a).localeCompare(ordem(b)));
export const marcados = () => posts().filter(p => situacao(p) === 'marcado')
  .sort((a, b) => `${a.agenda.dia}${a.agenda.hora}`.localeCompare(`${b.agenda.dia}${b.agenda.hora}`));
export const semanaToda = () => [0, 1, 2, 3, 4, 5, 6].map(n => mais(hoje(), n));
export const vazios = () => semanaToda().filter(dia => !doDia(dia).length);

const minutos = hora => Number(hora.slice(0, 2)) * 60 + Number(hora.slice(3));
export function ocupada(p, dia, hora) {
  if (`${dia}${hora}` <= `${hoje()}${agoraMesmo()}`) return true;
  return marcados().some(o => o.id !== p.id && o.agenda.dia === dia && Math.abs(minutos(o.agenda.hora) - minutos(hora)) < PERTO);
}
export function alvo(p) {
  if (situacao(p) === 'marcado') return { dia: p.agenda.dia, hora: p.agenda.hora };
  const hora = S.dados.sugestao_hora;
  let dia = hoje();
  while (doDia(dia).length || ocupada(p, dia, hora)) dia = mais(dia, 1);
  return { dia, hora };
}

const vale = (p, e) => e && (e.agora || !ocupada(p, e.dia, e.hora));
function jaOuVaga(p) {
  if (!p.vaga || p.vaga.agora) return { agora: true };
  return p.vaga.dia ? { dia: p.vaga.dia, hora: p.vaga.hora } : alvo(p);
}
const querJa = (p, e) => (e ? e.agora : situacao(p) === 'falhou' && !S.semRede);
export function plano(p) {
  if (situacao(p) === 'marcado') return alvo(p);
  const e = S.escolhas[p.id];
  if (!parado() && querJa(p, e)) return jaOuVaga(p);
  return vale(p, e) && !e.agora ? e : alvo(p);
}

export const falhas = p => p.checks.filter(c => !c.ok && !(c.id === 'conta' && p.caminho === 'mao'));
export const barrado = p => falhas(p).some(c => c.bloqueia && c.id !== 'aprovado');
export const pedeCiencia = p => falhas(p).find(c => c.id === 'duplicado' && !c.bloqueia);

export const nomeDaImagem = url => (url ?? '').split('?')[0].split('/').pop();
export const mini = p => p.partes[0].imagem ? `<img class="mini" src="${limpo(p.partes[0].capa ?? p.partes[0].imagem)}" alt="">` : '';
export const daMidia = parte => (parte.capa ? 'o vídeo' : 'a imagem');
export const botaoLeve = (a, texto, p, outros = '') => `<button class="leve" data-a="${a}" data-id="${limpo(p?.id)}" ${outros}>${texto}</button>`;

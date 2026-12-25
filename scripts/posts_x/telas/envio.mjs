import { S, lembrado, lembrar, post } from './nucleo.mjs';

const { navigator } = globalThis;
const ESPERA = 10e3;
const ESPERA_DO_ENVIO = 120e3;
const GUARDAVEIS = ['agendar', 'tirar', 'recusar', 'comentar', 'caminho'];
export const SEM_RESPOSTA = 'Sem resposta do servidor. Confira no X antes de tocar de novo.';

export const fila = () => lembrado('fila') ?? [];

const EFEITOS = {
  agendar(p, { dia, hora, caminho }) {
    p.agenda = { estado: 'marcado', dia, hora, no_ar: 0, total: p.partes.length, links: [], aviso: '', sai_sozinho: true };
    Object.assign(p, { estado: 'aprovado', caminho, guardado: true });
  },
  tirar(p) { Object.assign(p, { agenda: null, guardado: true }); },
  recusar(p, _, dados) {
    dados.posts = dados.posts.filter(o => o !== p);
    dados.recusados.push({ id: p.id, titulo: p.titulo, guardado: true });
  },
  comentar(p, { comentario }) {
    p.comentarios.push({ comentario });
    Object.assign(p, { estado: 'mudando', agenda: null, guardado: true });
  },
  caminho(p, { caminho, lembrar: sempre }, dados) {
    p.caminho = caminho;
    if (sempre) dados.caminho_padrao = caminho;
  },
};

export function montar(copia) {
  const dados = structuredClone(copia);
  for (const p of dados.posts) {
    for (const parte of p.partes) parte.imagem &&= `${parte.imagem}?s=${p.selo.slice(0, 16)}`;
  }
  for (const { acao, corpo } of fila()) {
    const p = dados.posts.find(o => o.id === corpo.id);
    if (p) EFEITOS[acao](p, corpo, dados);
  }
  return dados;
}

async function falar(caminho, opcoes, espera) {
  try {
    const r = await fetch(caminho, { ...opcoes, cache: 'no-store', signal: AbortSignal.timeout(espera) });
    if (r.status >= 500 && !r.headers.get('Content-Type')?.includes('json')) return { caiu: true };
    const dados = await r.json();
    return r.ok ? { dados } : { erro: dados.erro ?? 'não deu certo' };
  } catch { return { caiu: true }; }
}
const mandar = (acao, corpo) => falar(acao, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'X-Na-Mao': '1' },
  body: JSON.stringify(corpo),
}, ['agora', 'conferir'].includes(acao) ? ESPERA_DO_ENVIO : ESPERA);

function guardar(acao, corpo) {
  if (!lembrar('fila', [...fila(), { n: crypto.randomUUID(), acao, corpo }])) return { erro: 'Sem internet, e não consegui guardar neste aparelho' };
  S.dados = montar(lembrado('copia').dados);
  return { guardado: true };
}

export async function pedir(acao, corpo) {
  const guardavel = GUARDAVEIS.includes(acao);
  if (guardavel && (fila().length || !navigator.onLine)) return guardar(acao, corpo);
  const r = await mandar(acao, corpo);
  S.semRede = Boolean(r.caiu);
  if (!r.caiu) return r;
  if (guardavel) return guardar(acao, corpo);
  return { erro: acao === 'agora' ? SEM_RESPOSTA : 'Sem internet. Nada mudou, toque de novo quando voltar', caiu: true };
}

export function desistir(id) {
  const ultima = fila().findLast(i => i.corpo.id === id && i.acao !== 'caminho');
  lembrar('fila', fila().filter(i => i.n !== ultima?.n));
  S.dados = montar(lembrado('copia').dados);
}

const NOMES = { agendar: 'marcar', tirar: 'tirar da agenda', recusar: 'recusar', comentar: 'mandar o pedido de', caminho: 'trocar o caminho de' };
async function esvaziar() {
  const recusas = [];
  let foram = 0;
  while (fila().length) {
    const [item] = fila();
    const r = await mandar(item.acao, item.corpo);
    if (r.caiu) return { caiu: true, recusas, foram };
    lembrar('fila', fila().filter(i => i.n !== item.n));
    if (r.erro) recusas.push(`Não consegui ${NOMES[item.acao]} “${post(item.corpo.id)?.titulo ?? 'um post'}”: ${r.erro}`);
    else foram++;
  }
  return { recusas, foram };
}

let correndo = null;
async function sincronizarUmaVez() {
  const envio = await esvaziar();
  const lido = envio.caiu ? envio : await falar('dados.json', {}, ESPERA);
  S.semRede = Boolean(lido.caiu);
  if (lido.dados) lembrar('copia', { dados: lido.dados, em: Date.now() });
  return { recusas: envio.recusas, foram: envio.foram, dados: lido.dados && montar(lido.dados), erro: lido.erro };
}
export function sincronizar() {
  correndo ??= sincronizarUmaVez().finally(() => { correndo = null; });
  return correndo;
}

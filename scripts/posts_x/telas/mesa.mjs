import {
  $, S, barrado, caminhoDe, dinheiro, horaDoMs, lembrado, limpo, marcados, nomeDia, ocupada, parado, pelo, pendentes, plano, post,
  posts, quando, selo, situacao, vazios,
} from './nucleo.mjs';
import { fila } from './envio.mjs';
import { comecoUsado } from './folhas.mjs';
import { barra } from './lista.mjs';
import { notasDe } from './notas.mjs';
import { ajustarImagens } from './pc.mjs';
import { xPost } from './post.mjs';
import { guardarVideos } from './video.mjs';
import { esperaServidor, faixas, noRobo, porqueNaoSai, recado } from './recados.mjs';

const PERFIL = 'https://x.com/fromvinicius';
const URGENTES = ['robo', 'duvida', 'falhou', 'mao'];
const meiaSaida = p => p.agenda?.no_ar > 0;
export const anotavel = p => !esperaServidor(p) && !meiaSaida(p) && ['decidir', 'falhou', 'marcado', 'mudando'].includes(situacao(p));

export function atual() {
  const visto = post(S.foco);
  if (visto) return visto;
  if (S.so && pendentes().length) return pendentes()[0];
  return posts().find(p => esperaServidor(p) || URGENTES.includes(situacao(p))) ?? pendentes()[0];
}
export function vizinho(p, passo) {
  const espera = pendentes();
  if (!espera.length) return null;
  const i = espera.indexOf(p);
  if (i < 0) return espera[0];
  return espera[(i + passo + espera.length) % espera.length];
}

const semRede = () => (S.semRede ? 'disabled' : '');
const botao = (acao, texto, p, outros = '') => `<button data-a="${acao}" data-id="${limpo(p.id)}" ${outros}>${texto}</button>`;
const principal = (acao, texto, p, outros = '') => `<button class="principal" data-a="${acao}" data-id="${limpo(p.id)}" ${outros}>${texto}</button>`;
const anotar = (p, texto = 'Anotar') => botao('anotar', texto, p);
const conferir = p => `Conferir no X${S.semRede ? '' : `, ${dinheiro(p.saida?.custo_usd ?? p.partes.length / 1000)}`}`;
const links = p => (p.saida?.links ?? []).map((l, i) => `<a href="${limpo(l)}" target="_blank" rel="noopener">Ver no X${i ? `, parte ${i + 1}` : ''}</a>`);
const depois = p => (pendentes().length > 1 && pendentes().includes(p) ? botao('depois', 'Depois', p) : '');
function voltar(p) {
  if (!pendentes().length && URGENTES.includes(situacao(p))) return '<button class="principal" data-a="lista">Ver tudo</button>';
  return `<button class="principal" data-a="segue">${pendentes().length ? 'Voltar ao que falta' : 'Voltar'}</button>`;
}

const hora = p => {
  const e = plano(p);
  return e.agora ? 'agora' : `${nomeDia(e.dia)}, ${e.hora}`;
};
const parteHora = p => botao('quando', hora(p), p);
const parteCaminho = p => (p.caminho ? botao('caminhos', pelo(p), p) : `por ${botao('caminhos', 'onde? Escolha', p, 'class="pede"')}`);
function parteComeco(p) {
  const total = p.opcoes.textos.length;
  const n = comecoUsado(p);
  if (!total || (total === 1 && n === 0)) return '';
  return ` com o ${botao('comecos', n < 0 ? 'texto mudado' : `começo ${n + 1} de ${total}`, p)}`;
}

function travado(p) {
  const c = caminhoDe(p);
  return barrado(p) || (p.caminho && !c?.pronto);
}
function verboDe(p) {
  if (situacao(p) === 'falhou') return meiaSaida(p) ? 'Mandar o que falta' : 'Tentar de novo';
  return parado() ? 'Só guardar para' : 'Marcar para';
}
function comRede(acao, texto, p) {
  if (S.semRede) return principal(acao, `${acao === 'mao' ? 'Abrir o X' : 'Postar agora'} precisa de internet`, p, 'disabled');
  return principal(acao, texto, p, travado(p) ? 'disabled' : '');
}
function botaoDoSim(p) {
  const e = plano(p);
  if (p.caminho === 'mao') return comRede('mao', 'Abrir o X com o texto pronto', p);
  if (e.agora) return comRede('agora', situacao(p) === 'falhou' ? `${verboDe(p)} agora` : 'Postar agora', p);
  return principal('marcar', `${verboDe(p)} ${hora(p)}`, p, `data-dia="${e.dia}" data-hora="${e.hora}" ${travado(p) ? 'disabled' : ''}`);
}
function fraseDoSim(p) {
  if (p.caminho === 'mao') return `Você posta ${parteCaminho(p)}${parteComeco(p)}.`;
  if (parado()) return `Fica guardado para ${parteHora(p)} ${parteCaminho(p)}${parteComeco(p)}.`;
  return `Sai ${parteHora(p)} ${parteCaminho(p)}${meiaSaida(p) ? '' : parteComeco(p)}.`;
}
const aberto = p => ({
  frase: fraseDoSim(p),
  principal: botaoDoSim(p),
  saidas: meiaSaida(p) ? [...links(p), depois(p)] : [anotar(p), depois(p), botao('recusar', 'Recusar', p)],
});

function esperando(p) {
  const tira = p.tirando || p.pendente.acao === 'tirar';
  const frase = tira ? 'Falta o servidor confirmar que não sai.' : `Falta o servidor confirmar ${nomeDia(p.pendente.dia)}, ${p.pendente.hora}.`;
  return {
    frase,
    principal: principal('tentar', 'Tentar de novo', p),
    saidas: [tira ? '' : botao('tirar', 'Tirar da agenda', p), pendentes().some(o => o !== p) ? '<button data-a="segue">Voltar ao que falta</button>' : ''],
  };
}
function marcadoComNota(p, n) {
  const hoje = parado() || porqueNaoSai(p) ? 'Está marcado para' : 'Vai sair';
  return `${hoje} ${quando(p)}, sem ${n > 1 ? 'as suas notas' : 'a sua nota'}. Mandar tira da agenda.`;
}
const comNotas = p => {
  const n = notasDe(p).length;
  const varias = n > 1 ? `${n} notas` : '1 nota';
  return {
    frase: situacao(p) === 'marcado' ? marcadoComNota(p, n) : 'Volta refeito, e só sai com outro toque seu.',
    principal: principal('mandarNotas', `Mandar ${varias} e refazer`, p),
    saidas: [botao('limparNotas', n > 1 ? 'Apagar as notas' : 'Apagar a nota', p), anotar(p, 'Anotar mais')],
  };
};

function marcado(p) {
  const deNovo = p.agenda.segura && !ocupada(p, p.agenda.dia, p.agenda.hora);
  const { dia, hora: h } = p.agenda;
  return {
    frase: parado() ? `Envio parado. Era para ${parteHora(p)} ${parteCaminho(p)}.` : `${selo('marcado')} para ${parteHora(p)} ${parteCaminho(p)}${parteComeco(p)}.`,
    principal: deNovo ? principal('marcar', `Marcar de novo para ${quando(p)}`, p, `data-dia="${dia}" data-hora="${h}"`) : voltar(p),
    saidas: [anotar(p), botao('tirar', 'Tirar da agenda', p)],
  };
}
function duvida(p) {
  const abrir = classe => `<a class="${classe}" href="${PERFIL}" target="_blank" rel="noopener">Abrir o X</a>`;
  return {
    frase: `${selo('duvida', 'Não sei')} se saiu. Confira no X.`,
    principal: p.robo ? abrir('principal') : principal('conferir', conferir(p), p, semRede()),
    saidas: [p.robo ? '' : abrir(''), pendentes().length ? '<button data-a="segue">Voltar ao que falta</button>' : ''],
  };
}
const MANDOS = {
  decidir: aberto,
  falhou: aberto,
  marcado,
  duvida,
  robo: p => ({ frase: `${selo('robo')} agora, pelo Robô.`, principal: voltar(p), saidas: [p.robo.cancelavel ? botao('tirar', 'Cancelar', p) : ''] }),
  mao: p => ({
    frase: `Você está postando ${pelo(p) || 'à mão'}. Já foi?`,
    principal: principal('postei', 'Já postei', p, semRede()),
    saidas: [botao('liberar', 'Não postei', p, semRede()), botao('passos', 'Abrir o X de novo', p), botao('conferir', conferir(p), p, semRede())],
  }),
  mudando: p => ({ frase: `${selo('mudando')} com as suas notas.`, principal: voltar(p), saidas: [anotar(p, 'Anotar mais'), botao('recusar', 'Recusar', p)] }),
  saiu: p => ({
    frase: `${selo('saiu')} ${quando(p)}${pelo(p) && !p.robo ? `, ${pelo(p)}` : p.robo ? ', pelo Robô' : ''}.`,
    principal: voltar(p),
    saidas: [...links(p), p.robo || p.saida?.situacao === 'conferido' ? '' : botao('conferir', conferir(p), p, semRede())],
  }),
};
function mandoDe(p) {
  if (esperaServidor(p)) return esperando(p);
  if (notasDe(p).length && anotavel(p)) return comNotas(p);
  return MANDOS[situacao(p)](p);
}
function mando(p) {
  const { frase, principal: maior, saidas } = mandoDe(p);
  return `<section class="mando"><h1 class="ordem">${frase}</h1>${maior}<div class="saidas">${saidas.filter(Boolean).join('')}</div></section>`;
}

function proximoASair() {
  const [p] = marcados();
  if (!p) return 'Nada marcado.';
  if (parado()) return `Envio parado. Era para ${quando(p)}.`;
  const motivo = porqueNaoSai(p);
  if (motivo) return `O próximo está marcado para ${quando(p)}, mas assim não sai: ${limpo(motivo)}.`;
  return `O próximo ${noRobo(p) ? 'está reservado para' : 'sai'} ${quando(p)}, ${pelo(p)}.`;
}
function notaEsquecida() {
  const p = marcados().find(o => notasDe(o).length);
  return p ? `<p>O post de ${quando(p)} tem nota que você não mandou.</p>${botao('focar', 'Ver o post', p)}` : '';
}
function acabou() {
  const n = vazios().length;
  const falta = n ? `${n === 1 ? 'Falta post para 1 dia' : `Faltam posts para ${n} dias`} dos próximos 7.` : 'A semana está cheia.';
  return `<section class="acabou"><h1>Nada para decidir.</h1><p>${proximoASair()}</p>${notaEsquecida()}<p>${falta}</p><button class="principal" data-a="novos" ${semRede()}>Pedir 3 posts novos</button></section>`;
}
function desenhar() {
  const p = atual();
  const em = lembrado('copia')?.em;
  const presos = posts().filter(o => situacao(o) === 'duvida' && o !== p);
  const alto = `${barra(em && horaDoMs(em))}${faixas(fila().length, pendentes().length, presos)}`;
  if (!p) return `${alto}${acabou()}`;
  const novo = p.id === S.ultimo ? '' : 'entra';
  S.ultimo = p.id;
  const curto = p.partes.length === 1 && !p.partes[0].imagem ? 'curto' : '';
  return `${alto}<section class="mesa"><div class="papel" data-rola="${limpo(p.id)}"><div class="${novo}">${recado(p)}<p class="tipo">${limpo(p.tipo)}</p><div class="prova ${curto}">${xPost(p, anotavel(p))}</div></div></div>${mando(p)}</section>`;
}
function voltarAoLugar({ id, y, aberto: estava }) {
  const papel = $('.papel');
  if (papel?.dataset.rola !== id) return;
  $('details.recado')?.toggleAttribute('open', estava);
  papel.scrollTop = y;
}
export function pintar() {
  if (!S.dados) return;
  const papel = $('.papel');
  const antes = papel && { id: papel.dataset.rola, y: papel.scrollTop, aberto: Boolean($('details.recado')?.open) };
  const devolver = guardarVideos();
  $('#app').innerHTML = desenhar();
  devolver();
  ajustarImagens();
  if (antes) voltarAoLugar(antes);
}

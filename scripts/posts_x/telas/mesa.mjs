import {
  $, S, icone, limpo, hoje, numero, semana, curto, nomeDia, dinheiro, situacao, posts, post, parado, decidir, titulo,
  caminhoDe, quando, doDia, marcados, semanaToda, vazios, alvo, falhas, barrado, ligadosHoje, mini, xPost, botaoLeve,
} from './nucleo.mjs';
import {
  acoesDe, botaoAgora, estadoDe, noRobo, recado, travaDoDia,
} from './folhas.mjs';
import { fila } from './envio.mjs';
import { ajustarImagens, proximos, rolarFila } from './pc.mjs';

export function atual() {
  const visto = post(S.foco);
  if (visto && situacao(visto) !== 'saiu') return visto;
  if (S.so && decidir().length) return decidir()[0];
  return posts().find(p => p.pendente || p.tirando || ['robo', 'duvida', 'falhou', 'mao'].includes(situacao(p))) ?? decidir()[0];
}

const ehDestino = (dia, p) => situacao(p) === 'decidir' && p.caminho !== 'mao' && alvo(p).dia === dia;
function classeDoDia(dia, o, p) {
  const destino = p && ehDestino(dia, p) ? 'destino' : '';
  return `${o ? situacao(o) : 'vazio'} ${destino} ${o && o === p ? 'aberto' : ''}`;
}
function celula(dia, p) {
  const [o, ...outros] = doDia(dia);
  const classe = classeDoDia(dia, o, p);
  const cabeca = `<small>${dia === hoje() ? 'hoje' : semana(dia)}${outros.length ? ` +${outros.length}` : ''}</small>`;
  if (!o) return `<div class="${classe}">${cabeca}<i class="buraco">${numero(dia)}</i><em>vazio</em></div>`;
  return `<button class="${classe}" data-a="${situacao(o) === 'saiu' ? 'ler' : 'focar'}" data-id="${limpo(o.id)}" aria-label="${curto(dia)}: ${limpo(titulo(o))}">${cabeca}${mini(o) || '<i class="letras">Aa</i>'}<em>${limpo(titulo(o))}</em></button>`;
}

const HOJE = {
  falhou: () => '<b class="ruim">Hoje não saiu</b>',
  duvida: () => '<b class="ruim">Hoje: confira</b>',
  saiu: () => '<b>Hoje já saiu</b>',
  mao: () => '<b>Hoje: à mão</b>',
  marcado: o => (parado() ? '<b class="ruim">Hoje: parado</b>' : `<b>Hoje, ${o.agenda.hora}</b>`),
};
function fraseDeHoje() {
  const [o] = doDia(hoje());
  return o ? HOJE[situacao(o)](o) : '<b>Hoje: nada</b>';
}

function faixas() {
  const presos = posts().filter(p => situacao(p) === 'duvida');
  const guardadas = fila().length;
  const partes = [];
  if (parado()) partes.push(`<p class="faixa parada"><span><b>Envio parado.</b> Nada sai sozinho.</span><button data-a="soltar" ${S.semRede ? 'disabled' : ''}>Voltar a enviar</button></p>`);
  if (presos.length) partes.push(`<p class="faixa parada"><span><b>Fila travada.</b> Não sei se um post saiu.</span><button data-a="focar" data-id="${limpo(presos[0].id)}">Ver</button></p>`);
  if (S.so) partes.push(`<p class="faixa"><span>Só os posts deste link: <b>${decidir().length} para decidir</b></span><button data-a="verTodos">Ver todos</button></p>`);
  if (S.semRede) {
    const texto = guardadas ? `${guardadas} ${guardadas > 1 ? 'mudanças guardadas' : 'mudança guardada'} aqui. Só vale quando a internet voltar.` : 'O que já está marcado sai na hora.';
    partes.push(`<p class="faixa">${icone('sem')}<span><b>Sem internet.</b> ${texto}</span></p>`);
  }
  return partes.join('');
}

const conectar = f => (f.id === 'conta' ? ' <a href="../conectar">Conectar</a>' : '');
function avisosDe(p, c) {
  const itens = falhas(p).map(f => `<li class="${f.bloqueia ? 'barra' : ''}">${limpo(f.frase)}${conectar(f)}</li>`);
  if (p.aviso_texto) itens.push(`<li>${limpo(p.aviso_texto[0].toUpperCase() + p.aviso_texto.slice(1))}</li>`);
  if (c && !c.pronto) itens.unshift(`<li class="barra">${limpo(c.nome)}: ${limpo(c.motivo)}. Escolha outro</li>`);
  return itens;
}
function botaoCaminho(p, c) {
  const botao = `data-a="caminhos" data-id="${limpo(p.id)}"`;
  if (!c) return `<button class="pede" ${botao}><b>Escolha como ele vai para o X</b><small>Ligado hoje: ${limpo(ligadosHoje())}</small></button>`;
  return `<button ${botao}>Vai para o X por: <b>${limpo(c.nome)}</b>${c.id === 'api' ? `, ${dinheiro(p.custo_usd)}` : ''}</button>`;
}
function checks(p) {
  if (!['decidir', 'marcado', 'falhou'].includes(situacao(p))) return '';
  const c = caminhoDe(p);
  const itens = avisosDe(p, c);
  return `<section class="checks">${itens.length ? `<ul>${itens.join('')}</ul>` : ''}<div>${botaoCaminho(p, c)}
    ${itens.length ? '' : `<span class="certo">${icone('feito')}Tudo certo</span>`}</div></section>`;
}

const bloco = (dia, hora, frase) => `<b class="num">${numero(dia)}</b><span>${frase}<b>${nomeDia(dia)}, ${hora}</b></span>`;
function acoesNaMao(p) {
  const trava = S.semRede || barrado(p) ? 'disabled' : '';
  return `<div class="pes"><div class="junto"><button class="marcar cheio" data-a="mao" data-id="${limpo(p.id)}" ${trava}><span>${S.semRede ? 'Precisa de internet' : 'Você toca em Postar lá'}<b>Abrir o X com o texto pronto</b></span></button></div>
    <div class="trio duo">${botaoLeve('mudar', 'Pedir mudança', p)}${botaoLeve('recusar', 'Recusar', p)}</div></div>`;
}
const marcadoComo = p => (noRobo(p) ? 'Reservado pelo Robô' : 'Já marcado, sai');
const nomesDeMarcado = p => (noRobo(p) ? ['Mudar hora', 'Cancelar'] : ['Mudar o dia', 'Tirar da agenda']);
function primeiroBotao(p, decide) {
  const { dia, hora } = alvo(p);
  if (!decide) return `<div class="ja">${bloco(dia, hora, parado() ? 'Parado, era para' : marcadoComo(p))}</div>`;
  return `<button class="marcar" data-a="marcar" data-id="${limpo(p.id)}" data-dia="${dia}" data-hora="${hora}" ${travaDoDia(p)}>${bloco(dia, hora, parado() ? 'Só guardar para' : 'Marcar para')}</button>`;
}
function acoesDaMesa(p) {
  const decide = situacao(p) === 'decidir';
  if (!decide && situacao(p) !== 'marcado') return acoesDe(p);
  if (decide && p.caminho === 'mao') return acoesNaMao(p);
  const [mudar, tirar] = nomesDeMarcado(p);
  return `<div class="pes"><div class="junto">${primeiroBotao(p, decide)}${botaoLeve('quando', decide ? 'Outro dia' : mudar, p)}</div>
    <div class="trio">${botaoAgora(p)}${botaoLeve('mudar', 'Pedir mudança', p)}${decide ? botaoLeve('recusar', 'Recusar', p) : botaoLeve('tirar', tirar, p)}</div></div>`;
}

function cartaz() {
  const [p] = marcados();
  return p ? `<button class="cartaz" data-a="focar" data-id="${limpo(p.id)}"><span>Próximo a sair: ${quando(p)}</span>${mini(p) || `<b>${limpo(titulo(p))}</b>`}</button>` : '';
}
function acabou(n) {
  const meio = n ? `<p class="enorme"><b>${n}</b><span>${n > 1 ? 'dias' : 'dia'}</span></p>` : cartaz();
  const frase = n > 1 ? 'Faltam posts para' : 'Falta post para';
  return `<section class="acabou"><h1>${n ? frase : 'Semana cheia'}</h1>${meio}<button class="marcar" data-a="novos" ${S.semRede ? 'disabled' : ''}>Pedir 3 posts novos</button></section>`;
}
function cabeca(p) {
  const espera = decidir();
  const i = espera.indexOf(p);
  if (i < 0) return `<h1>${estadoDe(p)}</h1>${espera.length ? `<button class="volta" data-a="focar" data-id="${limpo(espera[0].id)}">Decidir ${espera.length}</button>` : ''}`;
  const setas = espera.length > 1 ? `<button data-a="andar" data-passo="-1" aria-label="Anterior">${icone('antes')}</button><button data-a="andar" data-passo="1" aria-label="Próximo">${icone('depois')}</button>` : '';
  const novidade = p.mudou ? 'Versão nova' : 'Falta decidir';
  return `<h1>${p.estado === 'aprovado' ? 'Você já aprovou' : novidade} <span>${i + 1} de ${espera.length}</span></h1>${setas}`;
}
function frase(n) {
  const suspeitos = posts().filter(o => situacao(o) === 'saiu' && o.saida?.falhas.length).length;
  const cheia = n > 1 ? `${n} vazios` : '1 vazio';
  const historia = `<button class="historia-abre ${suspeitos ? 'ruim' : ''}" data-a="historia">Já saiu${suspeitos ? ` (${suspeitos}!)` : ''}</button>`;
  const parar = parado() ? '' : `<button class="para" data-a="parar" ${S.semRede ? 'disabled' : ''}>Parar</button>`;
  return `<div class="frase">${fraseDeHoje()} <span>${n ? cheia : 'semana cheia'}</span><div class="direita">${historia}${parar}</div></div>`;
}
function desenhar() {
  const p = atual();
  const n = vazios().length;
  const tira = `<section class="agenda">${frase(n)}<div class="tira">${semanaToda().map(dia => celula(dia, p)).join('')}</div>${proximos(p)}</section>`;
  if (!p) return `${faixas()}${tira}${acabou(n)}`;
  const novo = p.id === S.ultimo ? '' : 'entra';
  S.ultimo = p.id;
  return `${faixas()}${tira}<section class="mesa"><div class="cabeca">${cabeca(p)}</div><div class="papel" data-rola="${limpo(p.id)}"><div class="${novo}">${recado(p)}${xPost(p)}</div></div><div class="lado">${checks(p)}${acoesDaMesa(p)}</div></section>`;
}
function voltarAoLugar({ id, y, aberto }) {
  const papel = $('.papel');
  if (papel?.dataset.rola !== id) return;
  $('details.recado')?.toggleAttribute('open', aberto);
  papel.scrollTop = y;
}
export function pintar() {
  if (!S.dados) return;
  const papel = $('.papel');
  const antes = papel && { id: papel.dataset.rola, y: papel.scrollTop, aberto: Boolean($('details.recado')?.open) };
  $('#app').innerHTML = desenhar();
  ajustarImagens();
  rolarFila();
  if (antes) voltarAoLugar(antes);
}

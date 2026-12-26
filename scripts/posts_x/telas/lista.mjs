import {
  $, S, decidir, hoje, limpo, mini, nomeDia, parado, pelo, pendentes, posts, quando, quandoFoi, semana, numero, semanaToda, selo, situacao,
  tempoDe, titulo,
} from './nucleo.mjs';
import { estadoDe } from './recados.mjs';
import { topo } from './folhas.mjs';

const da = estado => posts().filter(p => situacao(p) === estado);
const LADOS = {
  decidir: p => (p.estado === 'aprovado' || p.mudou ? `${estadoDe(p)} · ${tempoDe([p])}` : tempoDe([p])),
  marcado: p => `${p.agenda.hora}, ${pelo(p)}`,
  saiu: p => `${quando(p)}${p.saida?.falhas?.length ? ` · ${limpo(p.saida.falhas.join(', '))}` : ''}`,
};
const lado = p => LADOS[situacao(p)]?.(p) ?? limpo(estadoDe(p));
const linha = p => `<li>${mini(p) || '<i aria-hidden="true">Aa</i>'}<button data-a="focar" data-id="${limpo(p.id)}" aria-current="${p.id === S.ultimo}"><b>${limpo(titulo(p))}</b><small class="${p.saida?.falhas?.length ? 'ruim' : ''}">${lado(p)}</small></button></li>`;
const grupo = (estado, lista) => (lista.length ? `<h3>${selo(estado)} ${lista.length}</h3><ul>${lista.map(linha).join('')}</ul>` : '');

function dia(d) {
  const dele = da('marcado').filter(p => p.agenda.dia === d).sort((a, b) => a.agenda.hora.localeCompare(b.agenda.hora));
  const saidos = da('saiu').filter(p => quandoFoi(p)?.dia === d).length;
  const nome = d === hoje() ? 'Hoje' : `${semana(d)} ${numero(d)}`;
  const resto = [saidos && `${saidos} já saiu`, !saidos && !dele.length && 'vazio'].filter(Boolean).join('');
  return `<li class="dia"><b>${nome}</b><span>${resto.replace(/^([2-9]|\d\d+) já saiu$/, '$1 já saíram')}</span></li>${dele.map(linha).join('')}`;
}
function semanaDaLista() {
  const depois = da('marcado').filter(p => !semanaToda().includes(p.agenda.dia));
  return `<h3>${selo('marcado', 'Próximos 7 dias')}</h3><ul class="semana">${semanaToda().map(dia).join('')}</ul>${depois.length ? `<h3>Mais para a frente</h3><ul>${depois.map(p => linha(p).replace('<small class="">', `<small class="">${nomeDia(p.agenda.dia)}, `)).join('')}</ul>` : ''}`;
}
function recusados() {
  const lista = S.dados.recusados;
  const item = r => `<li><b>${limpo(r.titulo)}</b>${r.guardado ? '' : `<button data-a="trazer" data-id="${limpo(r.id)}" ${S.semRede ? 'disabled' : ''}>Trazer de volta</button>`}</li>`;
  return lista.length ? `<h3>${selo('recusado')} ${lista.length}</h3><ul class="fora">${lista.map(item).join('')}</ul>` : '';
}
export function folhaLista() {
  const saidos = da('saiu').sort((a, b) => (b.saiu_em || '').localeCompare(a.saiu_em || ''));
  const trava = S.semRede ? 'disabled' : '';
  const chave = parado() ? 'soltar' : 'parar';
  return `${topo('Tudo')}<div class="miolo lista">${['duvida', 'falhou', 'mao', 'robo'].map(e => grupo(e, da(e))).join('')}${grupo('decidir', decidir())}${grupo('mudando', da('mudando'))}
    ${semanaDaLista()}${grupo('saiu', saidos)}${recusados()}</div>
    <div class="pe saidas"><button data-a="novos" ${trava}>Pedir 3 posts novos</button><button data-a="${chave}" ${trava}>${parado() ? 'Voltar a enviar' : 'Parar tudo'}</button></div>`;
}

export function barra(em) {
  const faltam = pendentes();
  const erros = da('saiu').filter(p => p.saida?.falhas?.length).length;
  const conta = faltam.length ? `<b>${faltam.length === 1 ? 'Falta' : 'Faltam'} ${faltam.length}</b> · ${tempoDe(faltam)}` : '<b>Ver tudo</b>';
  return `<header class="barra"><p>${em ? `Atualizado ${em}` : ''}</p><button data-a="lista" aria-label="Abrir a lista com tudo">${erros ? `<em>${erros} com erro</em>` : ''}<span>${conta}</span></button></header>`;
}
export function levarAoAberto() {
  const lista = $('.lista');
  const item = $('.lista [aria-current=true]');
  if (!item) return;
  const longe = item.getBoundingClientRect().top - lista.getBoundingClientRect().top;
  lista.scrollTop = Math.max(0, longe - lista.clientHeight / 2);
}

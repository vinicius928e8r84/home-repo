import {
  $, S, alvo, caminhoDe, daMidia, dinheiro, falhas, hoje, icone, ligadosHoje, limpo, lembrado, mais, nomeDaImagem, nomeDia, numero,
  marcados, ocupada, parado, pelo, plano, post, quando, semana, situacao, titulo,
} from './nucleo.mjs';
import { notaEm, rascunho } from './notas.mjs';
import { xPost } from './post.mjs';
import { nota } from './recados.mjs';
import { tocador } from './video.mjs';

const { document } = globalThis;
const HORAS = ['09:00', '12:00', '18:30'];
const RESERVAS = ['21:30', '23:30'];
const DIAS = 14;
const LIMITE = 280;
const pilha = [];
export const F = { sempre: false, edicao: null, ponto: null, hora: null };

function escrever(html, classe = '') {
  if ($('#folha').contains($('#aviso'))) document.body.prepend($('#aviso'));
  $('#folha').className = classe;
  $('#folha').innerHTML = html;
}
export function abrir(folha) {
  pilha.push(folha);
  refolha();
  if (!$('#folha').open) $('#folha').showModal();
  $('#folha').scrollTop = 0;
}
export function refolha() {
  if (pilha.length) escrever(pilha.at(-1)());
}
export function voltarFolha() {
  pilha.pop();
  if (pilha.length) refolha(); else fecharFolha();
}
export function fecharFolha() {
  pilha.length = 0;
  Object.assign(F, { edicao: null, ponto: null, hora: null });
  if ($('#folha').open) $('#folha').close();
}
export const folhaAberta = () => $('#folha').open;
export const topo = t => `<div class="cabeca"><h2 tabindex="-1" autofocus>${t}</h2><button class="volta" data-a="${pilha.length > 1 ? 'voltar' : 'fechar'}">Voltar</button></div>`;
const semRede = () => (S.semRede ? 'disabled' : '');
const doToque = classe => (S.dados.automatico.aviso_do_toque ? `<p class="${classe}">${limpo(S.dados.automatico.aviso_do_toque)}</p>` : '');
const comId = (...[acao, id, texto, classe, outros = '']) => `<button class="${classe}" data-a="${acao}" data-id="${limpo(id)}" ${outros}>${texto}</button>`;

const CAMINHO = {
  api: p => [`${dinheiro(p.custo_usd)}`, 'Sai direto do servidor, mesmo com o PC desligado.'],
  site: () => ['De graça', 'Abre o X no Opera do seu PC e posta como você faria. Precisa do PC ligado, desbloqueado e sem ninguém mexendo.'],
  pc: () => ['', ''],
  mao: () => ['De graça', 'Abre o X com o texto pronto e você toca em Postar lá. Só a conferência custa.'],
};
const maiuscula = t => `${t[0].toUpperCase()}${t.slice(1)}`;
export function folhaCaminhos(id) {
  const p = post(id);
  const preso = c => (c.id === 'mao' && situacao(p) === 'marcado' ? 'tire da agenda primeiro' : c.motivo);
  const linha = ({ id: por }) => {
    const c = caminhoDe(p, por);
    const [custo, como] = CAMINHO[c.id](p);
    const texto = preso(c) ? `<p class="precisa">${limpo(maiuscula(preso(c)))}</p>` : `<p>${como}</p>${c.aviso ? `<p class="precisa">${limpo(maiuscula(c.aviso))}</p>` : ''}`;
    return `<button data-a="escolherCaminho" data-id="${limpo(id)}" data-caminho="${c.id}" aria-pressed="${p.caminho === c.id}" ${c.pronto && !preso(c) ? '' : 'disabled'}><b>${limpo(c.nome)}</b><span>${custo}</span>${texto}</button>`;
  };
  return `${topo('Por onde sai')}<div class="miolo"><p>Ligado hoje: <b>${limpo(ligadosHoje())}</b>. Escolher não posta nada.</p>
    <div class="caminhos">${S.dados.caminhos.map(linha).join('')}</div>
    <label class="lembrar"><input type="checkbox" id="sempre" ${F.sempre ? 'checked' : ''}>Usar também nos próximos</label></div>`;
}

const outrosDoDia = (id, dia) => marcados().filter(o => o.id !== id && o.agenda.dia === dia);
function linhaDoDia(p, dia, escolhido) {
  const ja = outrosDoDia(p.id, dia);
  const hora = h => {
    if (ocupada(p, dia, h)) return '<i></i>';
    return comId('usarHora', p.id, h, '', `data-dia="${dia}" data-hora="${h}" aria-pressed="${escolhido.dia === dia && escolhido.hora === h}" aria-label="${nomeDia(dia)}, ${h}"`);
  };
  return `<li><p><b>${dia === hoje() ? 'Hoje' : `${semana(dia)} ${numero(dia)}`}</b><small>${ja.length ? ja.map(o => o.agenda.hora).join(', ') : 'livre'}</small></p>${HORAS.map(hora).join('')}${comId('outraHora', p.id, 'Outra', '', `data-dia="${dia}" aria-label="Outra hora, ${nomeDia(dia)}"`)}</li>`;
}
function botaoJa(p) {
  if (parado()) return comId('mao', p.id, 'Postar à mão agora', 'principal clara', semRede());
  if (p.vaga && !p.vaga.agora) {
    const { dia, hora } = p.vaga;
    return dia ? comId('usarHora', p.id, `O quanto antes: ${nomeDia(dia)}, ${hora}`, 'principal clara', `data-dia="${dia}" data-hora="${hora}"`) : '';
  }
  return comId('usarAgora', p.id, S.semRede ? 'Agora precisa de internet' : 'Agora', 'principal clara', semRede());
}
export function folhaQuando(id) {
  const p = post(id);
  const marcado = situacao(p) === 'marcado';
  const escolhido = plano(p);
  const linhas = Array.from({ length: DIAS }, (_, n) => linhaDoDia(p, mais(hoje(), n), escolhido)).join('');
  return `${topo('Quando sai')}<div class="miolo">${marcado ? `<p>Marcado para <b>${quando(p)}</b>. Tocar em outra hora já muda.</p>` : ''}${doToque('')}${botaoJa(p)}
    <ul class="horas">${linhas}</ul></div>`;
}
export function acharHora(p, dia, hora) {
  return [hora, ...HORAS, ...RESERVAS].find(h => !ocupada(p, dia, h)) ?? hora;
}
export function folhaOutraHora(id, dia) {
  const p = post(id);
  F.hora ??= acharHora(p, dia, alvo(p).hora);
  const livre = !ocupada(p, dia, F.hora);
  const verbo = situacao(p) === 'marcado' ? 'Mudar para' : 'Usar';
  return `${topo(`${maiuscula(nomeDia(dia))}, que horas?`)}<div class="miolo"><label class="campo">Hora<input type="time" id="outra-hora" value="${F.hora}"></label>
    ${livre ? '' : nota('Essa hora já passou ou está a menos de 30 minutos de outro post.', 'barra')}</div>
    <div class="pe">${comId('usarHora', id, `${verbo} ${nomeDia(dia)}, ${F.hora}`, 'principal', `data-dia="${dia}" data-hora="${F.hora}" ${livre ? '' : 'disabled'}`)}</div>`;
}

const PRONTAS = {
  geral: p => ['Mais curto', 'Começo mais forte', 'Mais informal', p.partes[0].capa ? 'Outro vídeo' : p.partes[0].imagem ? 'Outra imagem' : 'Pôr uma imagem'],
  texto: () => ['Muito cara de IA', 'Gancho fraco', 'Não entendi', 'Está errado'],
  imagem: () => ['Outra imagem', 'Muito cara de IA', 'Não entendi', 'Está errado'],
  video: () => ['Outro vídeo', 'Mais curto', 'Não entendi', 'Está errado'],
};
const SOBRE = {
  geral: () => '<p>Para uma parte só, volte e toque nela.</p>',
  texto: trecho => `<blockquote>${limpo(trecho)}</blockquote>`,
  imagem: () => '',
  video: () => '',
};
const campoDaNota = (id, texto, sai) => `<form id="escrever" data-id="${limpo(id)}"><textarea rows="3" maxlength="2000" aria-label="Sua nota" placeholder="Ou escreva do seu jeito">${limpo(texto)}</textarea>
      <button class="principal" ${texto.trim() ? '' : 'disabled'}>${sai ? 'Mandar e tirar da agenda' : 'Guardar a nota'}</button></form>`;
const TITULO = { geral: 'Anotar no post todo', texto: 'Anotar nesta frase', imagem: 'Anotar na imagem', video: 'Anotar no vídeo' };
export function folhaAnotar(id) {
  const p = post(id);
  const { alvo: onde, chave, trecho } = F.ponto;
  const sai = situacao(p) === 'marcado';
  const feita = onde === 'geral' ? null : notaEm(p, chave, trecho);
  const extra = onde === 'geral' ? comId('editar', id, 'Mudar eu mesmo', '', semRede()) : '';
  const pronta = t => `<button type="button" data-a="notaPronta" data-id="${limpo(id)}" data-texto="${t}">${t}</button>`;
  return `${topo(TITULO[onde])}<div class="miolo">
    ${sai ? nota(`<b>Isto tira o post da agenda.</b> Ele perde ${quando(p)}, volta refeito e pede outro sim.`, 'aviso-troca') : ''}
    ${SOBRE[onde](trecho)}
    <div class="prontas">${PRONTAS[onde](p).map(pronta).join('')}</div>
    ${campoDaNota(id, rascunho(`${id}|${chave}`) || (feita?.texto ?? ''), sai)}
    <div class="saidas">${feita ? comId('apagarNota', id, 'Apagar a nota', '', `data-chave="${chave}" data-uid="${limpo(feita.uid)}"`) : ''}${extra}</div></div>`;
}

export function folhaComecos(id) {
  const p = post(id);
  const usado = comecoUsado(p);
  const secao = (o, n) => `<section ${n === usado ? 'data-usado' : ''}><h3>Começo ${n + 1}</h3>${[o.texto, o.texto2].filter(Boolean).map(t => `<p class="fala">${limpo(t)}</p>`).join('<hr>')}
    ${n === usado ? comId('fechar', id, 'Ficar com este', 'principal clara') : comId('usarComeco', id, `Usar o começo ${n + 1}`, 'principal', `data-n="${n}" ${semRede()}`)}</section>`;
  return `${topo('Qual começo?')}<div class="miolo"><p>É o mesmo post, com começos diferentes. Sai só o que você escolher.</p>
    ${situacao(p) === 'marcado' ? nota(`<b>Trocar tira o post da agenda.</b> Ele perde ${quando(p)}.`, 'aviso-troca') : ''}<div class="comecos">${p.opcoes.textos.map(secao).join('')}</div></div>`;
}
const igual = (p, o) => o.texto === p.partes[0].texto && (!o.texto2 || !p.partes[1] || o.texto2 === p.partes[1].texto);
export const comecoUsado = p => p.opcoes.textos.findIndex(o => igual(p, o));

export function folhaEditar(id) {
  const p = post(id);
  F.edicao ??= { textos: p.partes.map(t => t.texto), imagem: nomeDaImagem(p.partes[0].imagem), versao: p.versao };
  const e = F.edicao;
  const campos = e.textos.map((t, i) => `<label class="campo">${e.textos.length > 1 ? `Parte ${i + 1}` : 'Texto'}<textarea rows="7" data-parte="${i}">${limpo(t)}</textarea></label><small class="${[...t].length > LIMITE ? 'demais' : ''}" id="conta-${i}">${[...t].length} de ${LIMITE}</small>`).join('');
  const imagens = p.opcoes.imagens.map(o => `<button data-a="usarImagem" data-nome="${limpo(o.nome)}" aria-pressed="${o.nome === e.imagem}" aria-label="${limpo(o.legenda || 'Imagem')}"><img src="${limpo(o.capa ?? o.url)}" alt="">${o.capa ? '<b>Vídeo</b>' : ''}</button>`).join('');
  const video = p.opcoes.imagens.find(o => o.capa && o.nome === e.imagem);
  return `${topo('Mudar eu mesmo')}<div class="miolo editor">${situacao(p) === 'marcado' ? nota(`<b>Guardar tira o post da agenda.</b> Ele perde ${quando(p)}.`, 'aviso-troca') : ''}${campos}
    ${imagens ? `<h3>${p.opcoes.imagens.some(o => o.capa) ? 'Imagem ou vídeo' : 'Imagem'}</h3><div class="imagens">${imagens}<button data-a="usarImagem" data-nome="" aria-pressed="${!e.imagem}">Só o texto</button></div>` : ''}${video ? tocador({ imagem: video.url, capa: video.capa }, 'Vídeo escolhido') : ''}</div>
    <div class="pe">${comId('salvar', id, 'Guardar a versão nova', 'principal', semRede())}</div>`;
}

export function folhaPassos(id) {
  const p = post(id);
  const endereco = lembrado('abertos')?.[id];
  if (!endereco) return `${topo('Aberto em outro aparelho')}<div class="miolo"><p>Você abriu o X para este post em outro aparelho. Termine lá, ou responda aqui se já postou.</p></div>${respostas(id)}`;
  const imagem = (t, i) => (t.imagem ? `<img src="${limpo(t.capa ?? t.imagem)}" alt="${t.capa ? 'Capa do vídeo' : 'Imagem'} da parte ${i + 1}">${comId('guardarImagem', id, `Guardar ${daMidia(t)}`, 'principal clara', `data-parte="${i}"`)}` : '');
  const passos = p.partes.map((t, i) => (i
    ? `<li><b>Depois, responda ao seu post com a parte ${i + 1}</b><p class="fala">${limpo(t.texto)}</p>${comId('copiar', id, 'Copiar o texto', 'principal clara', `data-parte="${i}"`)}${imagem(t, i)}</li>`
    : `${t.imagem ? `<li><b>Guarde ${daMidia(t)}${t.capa ? ' e anexe no X' : ''}</b>${imagem(t, i)}</li>` : ''}<li><b>Abra o X e toque em Postar lá</b><a class="principal" href="${limpo(endereco)}" target="_blank" rel="noopener">Abrir o X com o texto pronto</a></li>`)).join('');
  return `${topo('Postar pelo X')}<div class="miolo"><ol class="passos">${passos}</ol></div>${respostas(id)}`;
}
const respostas = id => `<div class="pe saidas">${comId('postei', id, 'Já postei', '', semRede())}${comId('liberar', id, 'Não postei', '', semRede())}</div>`;

export const folhaCiente = (id, acao, corpo) => () => `${topo('Já tem um quase igual')}<div class="miolo"><p>${limpo(falhas(post(id)).find(c => c.id === 'duplicado')?.frase)}.</p>${xPost(post(id))}</div>
  <div class="pe">${comId('ciente', id, acao === 'agora' ? 'Postar mesmo assim' : 'Marcar mesmo assim', 'principal', `data-acao="${acao}" data-dia="${corpo.dia ?? ''}" data-hora="${corpo.hora ?? ''}"`)}</div>`;

export function folhaAntes(id) {
  const p = post(id);
  return `${topo('Como era')}<div class="miolo">${xPost({ ...p, partes: p.anterior.partes })}</div>`;
}


export const contagem = (p, s) => `<div class="contagem"><p>Vai ao ar no X, ${pelo(p)}, em</p><strong id="segundos">${s}</strong><p class="qual">${limpo(titulo(p))}</p>${doToque('qual')}<button class="principal" data-a="fechar">Não postar</button></div>`;
export const enviando = p => `<div class="contagem"><p>Postando…</p><p class="qual">${limpo(titulo(p))}</p></div>`;
export const noAr = (p, enderecos) => `<div class="contagem"><strong>${icone('feito')}</strong><p>No ar</p><p class="qual">${limpo(titulo(p))}</p><p>Falta conferir no X</p>${enderecos.map(l => `<a href="${limpo(l)}" target="_blank" rel="noopener">Ver no X</a>`).join('')}<button class="principal" data-a="fechar">Pronto</button></div>`;
export const pintarConta = html => escrever(html, 'conta');

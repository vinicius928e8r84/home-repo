import {
  $, S, alvo, barrado, botaoLeve, caminhoDe, dinheiro, doDia, falhas, hoje, icone, ligadosHoje, limpo, lembrado, mais,
  nomeDaImagem, nomeDia, numero, oQueMudou, ocupada, parado, post, posts, quando, semana, situacao, titulo, xPost,
} from './nucleo.mjs';

const { document } = globalThis;
const PERFIL = 'https://x.com/fromvinicius';
const HORAS = ['09:00', '12:00', '18:30'];
const PRONTOS = ['Mais curto', 'Começo mais forte', 'Mais informal'];
const LIMITE = 280;
const pilha = [];
export const F = { escolha: null, sempre: false, edicao: null, sobre: 'geral' };

function escrever(html, classe = '') {
  if ($('#folha').contains($('#aviso'))) document.body.append($('#aviso'));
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
  Object.assign(F, { escolha: null, edicao: null, sobre: 'geral' });
  if ($('#folha').open) $('#folha').close();
}
export const folhaAberta = () => $('#folha').open;
const topo = t => `<div class="topo"><h2 tabindex="-1" autofocus>${t}</h2><button class="fechar" data-a="${pilha.length > 1 ? 'voltar' : 'fechar'}">${pilha.length > 1 ? 'Voltar' : 'Fechar'}</button></div>`;
const semRede = () => (S.semRede ? 'disabled' : '');

const conferirNoX = p => botaoLeve('conferir', `<span>Conferir no X<small>${S.semRede ? 'precisa de internet' : dinheiro(p.saida?.custo_usd ?? p.partes.length / 1000)}</small></span>`, p, semRede());
const links = p => (p.saida?.links ?? []).map((l, i) => `<a class="leve" href="${limpo(l)}" target="_blank" rel="noopener">Ver no X${i ? `, parte ${i + 1}` : ''}</a>`);

const botaoMao = p => `<button class="leve agora-mao" data-a="mao" data-id="${limpo(p.id)}" ${semRede()}><span>Postar à mão<small>abre o X</small></span></button>`;
export function botaoAgora(p, texto = 'Postar agora') {
  if (parado()) return botaoMao(p);
  const trava = travaDoDia(p);
  if (p.vaga && !p.vaga.agora) {
    return `<button class="agora" data-a="marcar" data-id="${limpo(p.id)}" data-dia="${p.vaga.dia}" data-hora="${p.vaga.hora}" ${trava}>${icone('marcar')}<span>Agendar ${p.vaga.hora}<small>${nomeDia(p.vaga.dia)}, agora está ocupado</small></span></button>`;
  }
  return `<button class="agora" data-a="agora" data-id="${limpo(p.id)}" ${trava || semRede()}>${icone('agora')}<span>${texto}<small>${S.semRede ? 'precisa de internet' : 'sai em 5 s'}</small></span></button>`;
}
export const travaDoDia = p => (barrado(p) || (p.caminho && !caminhoDe(p).pronto) ? 'disabled' : '');
export const botaoMarcar = (p, { dia, hora } = alvo(p), verbo = 'Marcar para') => `<button class="marcar" data-a="marcar" data-id="${limpo(p.id)}" data-dia="${dia}" data-hora="${hora}" ${travaDoDia(p)}>${icone('marcar')}<span>${parado() ? 'Só guardar o dia' : verbo}<b>${nomeDia(dia)}, ${hora}</b></span></button>`;

const ACOES_DE = {
  robo: p => (p.robo.cancelavel ? botaoLeve('tirar', 'Cancelar', p) : ''),
  saiu: p => `${links(p).join('')}${p.robo || p.saida?.situacao === 'conferido' ? '' : conferirNoX(p)}`,
  mao: p => `${botaoLeve('passos', 'Abrir o X de novo', p)}${conferirNoX(p)}${botaoLeve('postei', 'Já postei', p, semRede())}${botaoLeve('liberar', 'Não postei', p, semRede())}`,
  duvida: p => `<a class="leve" href="${PERFIL}" target="_blank" rel="noopener">Abrir o X</a>${p.robo ? '' : conferirNoX(p)}`,
  mudando: p => botaoLeve('mudar', 'Pedir mais', p) + botaoLeve('recusar', 'Recusar', p),
  falhou: p => `${botaoAgora(p, p.agenda.no_ar ? 'Mandar o que falta' : 'Tentar de novo')}${botaoMarcar(p)}`,
};
export const acoesDe = p => `<div class="acoes ${situacao(p)}">${ACOES_DE[situacao(p)]?.(p) ?? ''}</div>`;

export const noRobo = p => p.caminho === 'site';
const comoSai = p => (noRobo(p) ? 'Reservado' : 'Sai');
const ESTADOS = {
  marcado: p => `${parado() ? 'Parado, era para' : comoSai(p)} ${quando(p)}`,
  mao: () => 'Você está postando',
  duvida: p => (p.robo?.estado === 'duvida' ? 'NÃO SEI: confira no X' : 'Não sei, confira'),
  robo: () => 'Postando agora',
  falhou: p => p.saida?.frase ?? `Não saiu ${quando(p)}`,
  mudando: () => 'O agente está mudando',
  saiu: p => `Saiu ${quando(p)}`,
  decidir: p => (p.mudou ? 'Versão nova, falta o seu sim' : 'Falta decidir'),
};
export const estadoDe = p => ESTADOS[situacao(p)](p);

const nota = (texto, classe = '') => `<p class="recado ${classe}">${texto}</p>`;
const RECADOS = {
  mao: p => nota(`Até você responder, nenhum outro caminho envia este post.${p.saida?.falhas?.length ? ` <b>${limpo(p.saida.falhas.join(', '))}.</b>` : ''}`),
  duvida: p => nota(p.robo?.estado === 'duvida' ? limpo(p.robo.frase) : `<b>Pode já ter saído.</b> A fila inteira espera. ${limpo((p.saida?.falhas ?? []).join(', '))}`, 'ruim'),
  robo: p => nota(limpo(p.robo.frase)),
  falhou: p => nota(limpo((p.saida?.falhas ?? []).join(', ') || p.agenda.aviso), 'ruim'),
  mudando: p => nota(`<b>Você pediu:</b> ${limpo(p.comentarios.at(-1)?.comentario)}. Ele só sai depois do seu novo sim.`),
  decidir: p => (p.mudou ? `<details class="recado"><summary><b>Mudou:</b> ${limpo(oQueMudou(p))}</summary>${p.anterior ? `<button data-a="antes" data-id="${limpo(p.id)}">Ver como era</button>` : ''}</details>` : ''),
  marcado: p => (noRobo(p) && !parado() ? reserva(p) : semSaida(p)),
};
const comeca = m => (m > 0 ? `<b>Começa em ${m} min.</b> ` : '<b>Começa agora.</b> ');
function reserva(p) {
  const { em_min: min, aviso, segura } = p.agenda;
  if (segura) return nota(`<b>Não vai sair: ${limpo(segura)}.</b> Se ainda quer, toque em Mudar hora para confirmar de novo.`, 'ruim');
  const falta = aviso ? ` <b>Agora falta: ${limpo(aviso)}.</b>` : '';
  return nota(`<b>Reservado: ${quando(p)}, pelo Robô, no seu PC.</b> ${min === null || min === undefined ? '' : comeca(min)}PC ligado e desbloqueado nessa hora, com o X aberto no Opera e sem ninguém mexendo.${falta}`, aviso ? 'ruim' : '');
}
const semSaida = p => (p.agenda.sai_sozinho || parado() ? '' : nota(`<b>Marcado, mas ainda não sai sozinho.</b> ${limpo(p.agenda.aviso || 'O envio está desligado ou a fila está travada.')}`, 'ruim'));
const roboNaoSaiu = p => (p.robo?.estado === 'nao_saiu' && situacao(p) === 'decidir' ? nota(limpo(p.robo.frase), 'ruim') : '');
const noRecado = (acao, nome, p) => `<button data-a="${acao}" data-id="${limpo(p.id)}">${nome}</button>`;
const tentar = p => noRecado('tentar', 'Tentar de novo', p);
const naoCancelou = p => nota(`<b>Ainda não cancelou. O post pode sair.</b> Sem resposta do servidor. ${tentar(p)}`, 'ruim');
function naoMarcou(p) {
  const { dia, hora } = p.pendente;
  const feito = p.agenda ? `Continua confirmado só ${quando(p)}.` : noRecado('tirar', 'Cancelar', p);
  return nota(`<b>Ainda não ${p.agenda ? 'mudou a hora' : 'reservou'}.</b> Sem resposta do servidor para ${nomeDia(dia)}, ${hora}. ${feito} ${tentar(p)}`, 'ruim');
}
function semResposta(p) {
  if (p.tirando || p.pendente?.acao === 'tirar') return naoCancelou(p);
  return p.pendente ? naoMarcou(p) : '';
}

export function recado(p) {
  if (S.trocou?.id === p.id) return nota('<b>O texto mudou enquanto você lia.</b> Leia a parte marcada antes de tocar.', 'aviso-troca');
  return semResposta(p) || roboNaoSaiu(p) + (RECADOS[situacao(p)]?.(p) ?? '');
}

const PRECO = {
  api: p => `${dinheiro(p.custo_usd)} por este post`,
  site: () => 'Pelo site do X, no seu PC, agora ou com hora marcada',
  pc: () => '',
  mao: () => 'Você toca em Postar no X. Só a conferência custa',
};
export function folhaCaminhos(id) {
  const p = post(id);
  const preso = c => (c.id === 'mao' && situacao(p) === 'marcado' ? 'tire da agenda primeiro' : c.motivo);
  const linha = c => `<button data-a="escolherCaminho" data-id="${limpo(id)}" data-caminho="${c.id}" aria-pressed="${p.caminho === c.id}" ${c.pronto && !preso(c) ? '' : 'disabled'}>${limpo(c.nome)}<small>${limpo(preso(c) ? `${preso(c)[0].toUpperCase()}${preso(c).slice(1)}` : [PRECO[c.id]?.(p), c.aviso].filter(Boolean).join('. '))}</small></button>`;
  return `${topo('Como ele vai para o X?')}<div class="miolo"><p class="explica">É quem leva o post até o X. Ligado hoje: <b>${limpo(ligadosHoje())}</b>. Escolher não posta nada.</p><label class="lembrar"><input type="checkbox" id="sempre" ${F.sempre ? 'checked' : ''}>Usar também nos próximos</label>
    <div class="caminhos">${S.dados.caminhos.map(linha).join('')}</div></div>`;
}

export function folhaQuando(id) {
  const p = post(id);
  F.escolha ??= { id, ...alvo(p) };
  const e = F.escolha;
  const dias = Array.from({ length: 14 }, (_, n) => {
    const dia = mais(hoje(), n);
    const tem = doDia(dia).filter(o => o.id !== id).length;
    return `<button data-a="escolherDia" data-dia="${dia}" aria-pressed="${e.dia === dia}" class="${tem ? 'tem' : ''}"><small>${semana(dia)}</small><b>${numero(dia)}</b><i>${tem ? `${tem} post${tem > 1 ? 's' : ''}` : 'vazio'}</i></button>`;
  }).join('');
  const horas = [...new Set([...HORAS, e.hora])].sort().map(h => `<button data-a="escolherHora" data-hora="${h}" aria-pressed="${e.hora === h}" ${ocupada(p, e.dia, h) ? 'disabled' : ''}>${h}</button>`).join('');
  const vizinho = doDia(e.dia).find(o => o.id !== id);
  const livre = !ocupada(p, e.dia, e.hora);
  return `${topo('Que dia ele sai?')}<div class="miolo"><div class="dias">${dias}</div>
    <div class="horas">${horas}<label>Outra<input type="time" id="outra-hora" value="${e.hora}"></label></div>
    <p class="nota">${vizinho ? `Nesse dia já tem ${quando(vizinho)}: ${limpo(titulo(vizinho))}` : ''}</p>${noRobo(p) ? '<p class="nota">Pelo Robô: PC ligado e desbloqueado nessa hora.</p>' : ''}${doToque('nota')}</div>
    <div class="acoes">${livre ? botaoMarcar(p, e, situacao(p) === 'marcado' ? 'Mudar para' : 'Marcar para') : '<p class="nota">Esse horário já passou ou está a menos de 30 minutos de outro post.</p>'}</div>`;
}
export function acharHora(p, dia, hora) {
  return [hora, ...HORAS, '21:30', '23:30'].find(h => !ocupada(p, dia, h)) ?? hora;
}

function opcoesDeAlvo(p) {
  const linhas = p.partes.flatMap(t => t.texto.split('\n').filter(Boolean)).map(l => ['texto', l, l]);
  const imagens = p.partes.map((t, i) => t.imagem && ['imagem', nomeDaImagem(t.imagem), p.partes.length > 1 ? `A imagem da parte ${i + 1}` : 'A imagem']).filter(Boolean);
  return [['geral', '', 'O post todo'], ...imagens, ...linhas];
}
export const alvoEscolhido = p => opcoesDeAlvo(p).find(([alvoDele, trecho]) => `${alvoDele}:${trecho}` === F.sobre) ?? ['geral', ''];
export function folhaMudar(id) {
  const p = post(id);
  const curtoDe = t => (t.length > 60 ? `${t.slice(0, 57)}…` : t);
  const alvos = opcoesDeAlvo(p).map(([a, trecho, nome]) => `<option value="${limpo(`${a}:${trecho}`)}" ${F.sobre === `${a}:${trecho}` ? 'selected' : ''}>${limpo(curtoDe(nome))}</option>`).join('');
  const prontos = [...PRONTOS, p.partes[0].imagem ? 'Outra imagem' : 'Pôr uma imagem'];
  return `${topo('O que mudar?')}<div class="miolo">${situacao(p) === 'marcado' ? nota(`Ia sair ${quando(p)}. Com o pedido, ele sai da agenda e espera o seu novo sim.`) : ''}
    <label class="sobre">Sobre<select id="sobre">${alvos}</select></label>
    <p class="nota">Um toque, e já vai:</p><div class="prontos">${prontos.map(t => `<button data-a="pedir" data-id="${limpo(id)}" data-pedido="${t}">${t}</button>`).join('')}</div>
    <form id="escrever" data-id="${limpo(id)}"><textarea aria-label="Escrever o pedido" placeholder="Ou escreva" rows="2"></textarea><button class="leve">Mandar</button></form>
    ${botaoLeve('editar', 'Mudar eu mesmo', p, semRede())}</div>`;
}

export function folhaEditar(id) {
  const p = post(id);
  F.edicao ??= { textos: p.partes.map(t => t.texto), imagem: nomeDaImagem(p.partes[0].imagem), versao: p.versao };
  const e = F.edicao;
  const campos = e.textos.map((t, i) => `<label>${e.textos.length > 1 ? `Parte ${i + 1}` : 'Texto'}<textarea rows="7" data-parte="${i}">${limpo(t)}</textarea></label><small class="${[...t].length > LIMITE ? 'demais' : ''}" id="conta-${i}">${[...t].length} de ${LIMITE}</small>`).join('');
  const versoes = p.opcoes.textos.map((o, i) => `<button data-a="usarTexto" data-id="${limpo(id)}" data-n="${i}">${limpo([o.texto, o.texto2].filter(Boolean).join('\n\n'))}</button>`).join('');
  const imagens = p.opcoes.imagens.map(o => `<button data-a="usarImagem" data-nome="${limpo(o.nome)}" aria-pressed="${o.nome === e.imagem}" aria-label="${limpo(o.legenda || 'Imagem')}"><img src="${limpo(o.url)}" alt=""></button>`).join('');
  return `${topo('Mudar eu mesmo')}<div class="miolo editor">${campos}
    ${imagens ? `<p class="nota">Imagem</p><div class="imagens">${imagens}<button data-a="usarImagem" data-nome="" aria-pressed="${!e.imagem}">Sem imagem</button></div>` : ''}
    ${versoes ? `<p class="nota">Ou use um texto pronto</p><div class="versoes">${versoes}</div>` : ''}</div>
    <div class="acoes"><button class="marcar" data-a="salvar" data-id="${limpo(id)}" ${semRede()}>Guardar a versão nova</button></div>`;
}

export function folhaPassos(id) {
  const p = post(id);
  const endereco = lembrado('abertos')?.[id];
  if (!endereco) return `${topo('Aberto em outro aparelho')}<div class="miolo"><p>Você abriu o X para este post em outro aparelho. Termine lá, ou responda aqui se já postou.</p></div>`;
  const imagem = (t, i) => (t.imagem ? `<img src="${limpo(t.imagem)}" alt="Imagem da parte ${i + 1}"><button class="leve" data-a="guardarImagem" data-id="${limpo(id)}" data-parte="${i}">Guardar a imagem</button>` : '');
  const passos = p.partes.map((t, i) => (i
    ? `<li><b>Depois, responda ao seu post com a parte ${i + 1}</b><p class="texto">${limpo(t.texto)}</p>${botaoLeve('copiar', 'Copiar o texto', p, `data-parte="${i}"`)}${imagem(t, i)}</li>`
    : `${t.imagem ? `<li><b>Guarde a imagem</b>${imagem(t, i)}</li>` : ''}<li><b>Abra o X e toque em Postar lá</b><a class="agora" href="${limpo(endereco)}" target="_blank" rel="noopener">${icone('agora')}<span>Abrir o X<small>com o texto pronto</small></span></a></li>`)).join('');
  return `${topo('Postar pelo X')}<div class="miolo"><ol class="passos">${passos}</ol></div>
    <div class="acoes">${botaoLeve('postei', 'Já postei', p, semRede())}${botaoLeve('liberar', 'Não postei', p, semRede())}</div>`;
}

export const folhaCiente = (id, acao, corpo) => () => `${topo('Já tem um quase igual')}<div class="miolo"><p>${limpo(falhas(post(id)).find(c => c.id === 'duplicado')?.frase)}.</p>${xPost(post(id))}</div>
  <div class="acoes"><button class="leve" data-a="fechar">Não</button><button class="marcar" data-a="ciente" data-id="${limpo(id)}" data-acao="${acao}" data-dia="${corpo.dia ?? ''}" data-hora="${corpo.hora ?? ''}">${acao === 'agora' ? 'Postar mesmo assim' : 'Marcar mesmo assim'}</button></div>`;

export function folhaPost(id) {
  const p = post(id);
  return `${topo(estadoDe(p))}<div class="miolo">${recado(p)}${conferencia(p)}${xPost(p)}</div>${acoesDe(p)}`;
}
const conferencia = p => (p.saida?.frase ? nota(`<b>${limpo(p.saida.frase)}</b>${p.saida.falhas.length ? `: ${limpo(p.saida.falhas.join(', '))}` : ''}`, p.saida.falhas.length ? 'ruim' : '') : '');

export function folhaAntes(id) {
  const p = post(id);
  return `${topo('Como era')}<div class="miolo">${xPost({ ...p, partes: p.anterior.partes })}</div>`;
}
export function folhaHistoria() {
  const saidos = posts().filter(p => situacao(p) === 'saiu').sort((a, b) => (b.saiu_em || '').localeCompare(a.saiu_em || ''));
  const linha = p => `<li><p class="quando">${estadoDe(p)}</p>${conferencia(p)}${xPost(p)}${acoesDe(p)}</li>`;
  const recusado = r => `<li><p class="quando">Recusado: ${limpo(r.titulo)}</p>${r.guardado ? '' : botaoLeve('trazer', 'Trazer de volta', r, semRede())}</li>`;
  const nada = saidos.length || S.dados.recusados.length ? '' : '<p class="nota">Nada saiu ainda.</p>';
  return `${topo('Já saiu')}<div class="miolo">${nada}<ul class="historia">${saidos.map(linha).join('')}${S.dados.recusados.map(recusado).join('')}</ul></div>`;
}

const doToque = classe => (S.dados.automatico.aviso_do_toque ? `<p class="${classe}">${limpo(S.dados.automatico.aviso_do_toque)}</p>` : '');
export const contagem = (p, s) => `<div class="contagem"><p>Vai ao ar no X, ${limpo(caminhoDe(p).nome)}, em</p><strong id="segundos">${s}</strong><p class="qual">${limpo(titulo(p))}</p>${doToque('qual')}<button class="parar" data-a="fechar">Não postar</button></div>`;
export const enviando = p => `<div class="contagem"><p>Postando…</p><p class="qual">${limpo(titulo(p))}</p></div>`;
export const noAr = (p, enderecos) => `<div class="contagem"><strong>${icone('feito')}</strong><p>No ar</p><p class="qual">${limpo(titulo(p))}</p><p>Falta conferir no X</p>${enderecos.map(l => `<a class="leve" href="${limpo(l)}" target="_blank" rel="noopener">Ver no X</a>`).join('')}<button class="parar" data-a="fechar">Pronto</button></div>`;
export const pintarConta = html => escrever(html, 'conta');

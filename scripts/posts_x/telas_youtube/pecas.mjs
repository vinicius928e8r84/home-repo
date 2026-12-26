import { S, icone, limpo, selo } from './nucleo.mjs';
import { V, atual, escolha, itens, midia, notaDe, notas, pendentes, quais, quando, relogio, tempo, titulo, verPar } from './dados.mjs';

const { document } = globalThis;
const ABERTOS = ['decidir', 'falhou', 'marcado'];
export const mexe = p => ['decidir', 'falhou'].includes(p.estado);
export const anota = p => ABERTOS.includes(p.estado);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const preso = () => (S.semRede ? 'disabled' : '');

export const barra = () => {
  const faltam = pendentes();
  return `<header class="barra"><span>Atualizado ${limpo(S.dados.lido)}</span><button data-a="lista">${faltam.length ? `<b>Faltam ${faltam.length}</b> · ${tempo(faltam)}` : '<b>Tudo decidido</b>'}</button></header>`;
};
export function faixa() {
  if (S.semRede) return `<p class="faixa">${icone('sem')}Sem internet. Cópia das ${limpo(S.dados.lido)}: dá para escolher e anotar, não para marcar.</p>`;
  if (S.dados.parado) return '<p class="faixa">Tudo parado. Nada sai até você soltar.</p>';
  return S.dados.copia ? '<p class="faixa">Exemplo: nada aqui é real nem sai.</p>' : '';
}

export const capaVista = p => (p.pares.length ? midia(p, `capa-${verPar(p)}`) : '');
export function cinema(p) {
  const capitulos = p.capitulos.length ? p.capitulos : [[0, '']];
  const capa = p.pares.length ? `<img class="capa" src="${capaVista(p)}" alt="Capa ${verPar(p) + 1}">` : '';
  return `<section class="cinema"><div class="tela"><video src="${midia(p, 'video')}" playsinline preload="metadata"></video>${capa}<button class="play" data-a="tocar" aria-label="Tocar ou parar"></button></div>
    <div class="trilho" role="slider" aria-label="Tempo do vídeo" aria-valuemin="0" aria-valuenow="0" tabindex="0">${capitulos.map(() => '<i></i>').join('')}<s></s></div>
    <p class="onde"><b>0:00</b><span></span><em></em></p></section>`;
}

const recado = (p, alvo) => {
  const n = notaDe(p, alvo);
  return n ? `<span class="minha">${limpo(n.texto)}</span>` : '';
};
const tocavel = (p, alvo, texto) => (anota(p)
  ? `<button class="toca" data-a="anotar" data-alvo="${alvo}" ${notaDe(p, alvo) ? 'data-tem' : ''}>${limpo(texto)}</button>${recado(p, alvo)}`
  : `<span class="toca">${limpo(texto)}</span>${recado(p, alvo)}`);

function papel(p, n) {
  const { par, teste } = escolha(p);
  if (p.curto) return n === par ? `${icone('feito')}Esta` : '';
  if (n === par) return `${icone('robo')}Sobe primeiro`;
  return teste.includes(n) ? `${icone('feito')}No teste` : 'Fora';
}
function cartao(p, n) {
  const nome = p.curto ? `Capa ${n + 1}` : `Par ${n + 1}`;
  const { par, teste } = escolha(p);
  const fora = p.curto ? n !== par : !teste.includes(n);
  return `<li><button data-a="par" data-n="${n}" aria-pressed="${n === verPar(p)}" ${fora ? 'data-fora' : ''}><img src="${midia(p, `capa-${n}`)}" alt="${nome}">${p.curto ? '' : `<b>${limpo(p.pares[n])}</b>`}<small>${papel(p, n)}</small></button></li>`;
}
function botoesDoPar(p) {
  const n = verPar(p);
  const { par, teste } = escolha(p);
  const nota = anota(p) ? `<button data-a="anotar" data-alvo="par-${n}" ${notaDe(p, `par-${n}`) ? 'data-tem' : ''}>Anotar</button>` : '';
  if (p.curto || !mexe(p) || p.pares.length < 2) return nota ? `<div class="papeis">${nota}</div>` : '';
  return `<div class="papeis"><button data-a="primeiro" data-n="${n}" aria-pressed="${n === par}">Sobe primeiro</button><button data-a="teste" data-n="${n}" aria-pressed="${teste.includes(n)}" ${n === par ? 'disabled' : ''}>No teste</button>${nota}</div>`;
}
function regra(p) {
  if (p.curto) return p.pares.length > 1 ? 'A capa de Short entra à mão, no YouTube Studio.' : '';
  if (p.pares.length < 2 || escolha(p).teste.length < 2) return p.pares.length > 1 ? 'Só um par escolhido: sem teste A/B.' : '';
  return S.dados.teste_liberado ? 'Depois de subir, o teste A/B é ligado no YouTube Studio.' : 'Teste A/B ainda não liberado no canal. A sua escolha fica guardada.';
}
export function pares(p) {
  if (!p.pares.length) return '';
  const diz = regra(p);
  return `<section class="pares ${p.curto ? 'em-pe' : ''}" aria-label="${p.curto ? 'Capas' : 'Capas e títulos'}"><ul>${p.pares.map((_, n) => cartao(p, n)).join('')}</ul>${botoesDoPar(p)}${recado(p, `par-${verPar(p)}`)}${diz ? `<p class="regra">${diz}</p>` : ''}</section>`;
}

const FOLGA = 2.4;
function falas(p) {
  return p.falas.map(([s, texto]) => {
    const capitulo = p.capitulos.find(([c]) => Math.abs(c - s) < FOLGA && p.falas.find(([f]) => Math.abs(c - f) < FOLGA)[0] === s);
    return `${capitulo ? `<h3>${limpo(capitulo[1])}</h3>` : ''}<div class="fala" data-s="${s}"><button data-a="ir" data-s="${s}" aria-label="Ir para ${relogio(s)}">${relogio(s)}</button><div>${tocavel(p, `fala-${s}`, texto)}</div></div>`;
  }).join('');
}
const descricao = p => `<div class="descricao">${p.partes[0].split('\n').map((linha, n) => (linha.trim() ? tocavel(p, `descricao-${n}`, linha) : '<br>')).join('')}</div>`;
export function textos(p) {
  if (!p.falas.length) return `<div class="texto">${p.titulo ? `<h2>${tocavel(p, 'titulo', p.titulo)}</h2>` : ''}${descricao(p)}</div>`;
  const aba = (nome, frase) => `<button role="tab" data-a="aba" data-nome="${nome}" aria-selected="${V.aba === nome}">${frase}</button>`;
  return `<div class="abas" role="tablist">${aba('falas', 'Falas')}${aba('descricao', 'Descrição')}</div><div class="texto">${V.aba === 'falas' ? falas(p) : descricao(p)}</div>`;
}

const comQual = p => {
  if (p.pares.length < 2) return p.curto ? 'Abre' : 'Sobe';
  return p.curto ? `Com a capa ${escolha(p).par + 1}, abre` : `Sobe com o par ${escolha(p).par + 1} e abre`;
};
function aHora(p) {
  if (p.situacao === 'ja') return 'para todos <b>já, em poucos minutos</b>';
  if (p.situacao === 'desligada') return `para todos <b>só se o YouTube for ligado aqui, até ${limpo(p.limite)}</b>`;
  return `para todos <b>${quando(p)}</b>`;
}
const VERBOS = { ja: () => 'Publicar em poucos minutos', marcado: p => `Marcar para ${quando(p)}`, desligada: () => 'Marcar, com o YouTube desligado' };
const doTeste = p => (!p.curto && escolha(p).teste.length > 1 ? `<small>Teste A/B com os pares ${quais(escolha(p).teste)}${S.dados.teste_liberado ? '' : ', quando o canal liberar'}</small>` : '');

const segue = () => `<button class="principal" data-a="segue">${pendentes().length ? 'Ver o que falta' : 'Voltar'}</button>`;
const saidas = (...botoes) => `<div class="saidas">${botoes.join('')}</div>`;
const saida = (acao, frase, livre) => `<button data-a="${acao}" ${livre ? '' : preso()}>${frase}</button>`;
function comNotas(p) {
  const n = notas(p).length;
  const perde = p.estado === 'marcado' ? `Sai da agenda e perde ${quando(p)}. ` : '';
  return `<p class="ordem">${perde}Volta refeito, e só sai com outro sim seu.</p><button class="principal" data-a="mandarNotas" ${preso()}>Mandar ${plural(n, 'nota', 'notas')} e refazer</button>${saidas(saida('anotarAqui', 'Anotar aqui', true), saida('limparNotas', n > 1 ? 'Apagar as notas' : 'Apagar a nota', true))}`;
}
function decidir(p) {
  const falha = p.estado === 'falhou' ? `<p class="ruim">${selo('falhou')}. ${limpo(p.aviso)}</p>` : '';
  const impede = p.problema ? `<p class="ruim">Não dá para marcar: ${limpo(p.problema)}</p>` : '';
  return `${falha}${impede}<p class="ordem">${comQual(p)} ${aHora(p)}.${doTeste(p)}</p><button class="principal" data-a="marcar" ${p.problema ? 'disabled' : preso()}>${VERBOS[p.situacao](p)}</button>${saidas(saida('anotarAqui', 'Anotar aqui', true), saida('depois', 'Depois', true), saida('recusar', 'Recusar'))}`;
}
const ESTADOS = {
  decidir, falhou: decidir,
  marcado: p => `<p class="ordem">${selo('marcado')}. ${comQual(p)} ${aHora(p)}.${doTeste(p)}</p>${segue()}${saidas(saida('anotarAqui', 'Anotar', true), saida('tirar', 'Tirar da agenda'))}`,
  mudando: p => `<p class="ordem">${selo('mudando')}. Com ${plural(p.notas.length, 'nota sua', 'notas suas')}. Volta aqui para outro sim.</p>${segue()}${saidas(saida('trazer', 'Desistir das notas'))}`,
  robo: () => `<p class="ordem">${selo('robo')}. Está subindo ou o YouTube está processando.</p>${segue()}`,
  duvida: () => `<p class="ordem">${selo('duvida')}. Pode ter saído. Confira no YouTube Studio; não vou repetir sozinho.</p>${segue()}`,
  saiu: p => `<p class="ordem">${selo('saiu')}. ${quando(p)}.</p>${segue()}${p.link.startsWith('https://') ? saidas(`<a href="${limpo(p.link)}" target="_blank" rel="noopener">Abrir no YouTube</a>`) : ''}`,
  recusado: () => `<p class="ordem">${selo('recusado')}. Não sai.</p>${segue()}${saidas(saida('trazer', 'Trazer de volta'))}`,
};
export const mando = p => (anota(p) && notas(p).length ? comNotas(p) : ESTADOS[p.estado](p));

const topo = t => `<div class="cabeca"><h2 tabindex="-1" autofocus>${t}</h2><button class="volta" data-a="fechar">Voltar</button></div>`;
const GRUPOS = { falhou: 'Falhou', decidir: 'Para decidir', mudando: 'Sendo refeito', robo: 'Saindo', duvida: 'Não sei', marcado: 'Marcado', saiu: 'Saiu', recusado: 'Recusado' };
export function lista() {
  const aberto = atual()?.id;
  const linha = p => `<li><button data-a="focar" data-id="${limpo(p.id)}" aria-current="${p.id === aberto}"><b>${limpo(titulo(p) || p.partes[0])}</b><small>${p.curto ? 'Short' : 'Vídeo longo'} · ${quando(p)}</small></button></li>`;
  const grupos = Object.keys(GRUPOS).map(estado => [estado, itens().filter(p => p.estado === estado)]).filter(([, deles]) => deles.length);
  return `${topo('Seus vídeos')}<div class="miolo lista">${grupos.map(([estado, deles]) => `<h3>${selo(estado)} · ${deles.length}</h3><ul>${deles.map(linha).join('')}</ul>`).join('') || '<p>Nenhum vídeo na fila.</p>'}</div>`;
}

const PRONTAS = {
  par: ['Não dá para ler', 'Não chama', 'Promete demais', 'Muito cara de IA'],
  titulo: ['Não chama', 'Promete demais', 'Longo demais', 'Muito cara de IA'],
  descricao: ['Longa demais', 'Falta o link', 'Promete demais', 'Muito cara de IA'],
  fala: ['Cortar isto', 'Legenda errada', 'Som ruim', 'Está parado'],
};
export function folhaDaNota(p, { alvo, nome, trecho }) {
  const n = notaDe(p, alvo);
  const perde = p.estado === 'marcado' ? `<p class="regra">Mandar a nota tira da agenda e perde ${quando(p)}.</p>` : '';
  return `${topo(limpo(nome))}<div class="miolo">${trecho ? `<blockquote>${limpo(trecho)}</blockquote>` : ''}${perde}
    <div class="prontas">${PRONTAS[alvo.split('-')[0]].map(frase => `<button data-a="pronta" data-texto="${frase}">${frase}</button>`).join('')}</div>
    <form id="escrever"><textarea rows="3" maxlength="1000" aria-label="A sua nota" placeholder="Ou escreva aqui">${limpo(n?.texto)}</textarea><button class="principal" ${n ? '' : 'disabled'}>Guardar a nota</button></form>
    ${n ? '<div class="saidas"><button data-a="apagarNota">Apagar a nota</button></div>' : ''}</div>`;
}
export function fim() {
  const marcados = itens().filter(p => p.estado === 'marcado');
  return `<section class="acabou"><h1>Nada para decidir</h1><p>${marcados.length ? `${plural(marcados.length, 'vídeo marcado', 'vídeos marcados')}. O próximo: ${quando(marcados[0])}.` : 'Quando houver um vídeo pronto, ele aparece aqui.'}</p></section>`;
}
export const pagina = p => {
  document.title = 'Meus vídeos';
  return `${barra()}${faixa()}<div class="mesa ${p.curto ? 'curto' : ''}">${cinema(p)}<section class="lado"><div class="painel"></div><footer class="mando"></footer></section></div>`;
};

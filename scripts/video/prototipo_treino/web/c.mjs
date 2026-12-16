import { NOTA, ajustarLinha, classes, esc, limites, rotulo, situacao } from './partes.mjs';

export const nome = 'Palco';
const ALTURA = 210;

function trilha(ctx) {
  return ctx.estado.dados.cenas.map(cena => `<span>${cena.pontos.flatMap(p => p.frases).map(f => {
    const classes = [f.id === ctx.frase.id ? 'ativa' : '', ctx.feitas.has(f.id) ? 'feita' : ''].join(' ');
    return `<button class="${classes}" data-acao="frase" data-id="${f.id}" title="${esc(f.texto)}"></button>`;
  }).join('')}</span>`).join('');
}

function dicas(ponto) {
  const itens = ponto.dicas.slice(0, 4).map(d => `<span><b>${esc(d.word)}</b> ${esc(d.respell)}</span>`).join('');
  return itens ? `<p class="dicas"><i>diga</i>${itens}</p>` : '<p class="dicas"></p>';
}

function palavra(p, ctx) {
  const nomes = classes({ p: true, forte: p.forte, fora: !p.dentro, 'no-trecho': !ctx.inteira && p.dentro, [p.estado]: p.estado });
  const pausa = p.pausa ? `<i class="pausa${p.pausaSua ? ' sua' : ''}"></i>` : '';
  return `<span class="${nomes}" data-i="${p.i}">${esc(p.t)}</span>${pausa}`;
}

const SITUACAO = {
  gravando: '<b class="rec"></b>gravando <span data-relogio></span> · espaço para parar',
  medindo: s => `<b class="gira"></b>o Whisper está ouvindo <span data-relogio></span>${s ? ` · costuma levar ${s} s` : ''}`,
  trecho: 'só este trecho · <button data-acao="limpar">esc volta à frase inteira</button>',
  livre: 'clique numa palavra, ou arraste por até três, para treinar só o trecho',
};

function celula(l, padrao) {
  const nota = l.nota === null ? '' : NOTA[l.nota];
  const modelo = l.modelo ? `<small>modelo ${l.modelo}</small>` : `<small>${l.unidade}</small>`;
  return `<div class="cel ${nota}${l === padrao ? ' padrao' : ''}"><h4>${l.nome}</h4><b>${l.voce ?? '—'}</b>${modelo}<p>${l.nome}: ${l.como}</p></div>`;
}

function leitura(ctx) {
  const pior = [...ctx.leitura].sort((a, b) => (b.nota ?? -1) - (a.nota ?? -1))[0];
  return ctx.leitura.map(l => celula(l, pior)).join('');
}

function comandos(ctx) {
  const semVoce = ctx.tentativa ? '' : ' disabled';
  const gravando = ctx.estado.gravando ? ' ligado' : '';
  const feitas = ctx.daFaixa.map((t, i) => `<button class="${t === ctx.tentativa ? 'ativa' : ''}" data-acao="tentativa" data-id="${t.id}">${i + 1}</button>`).join('');
  return `<div class="esq"><button data-acao="modelo"><kbd>enter</kbd>modelo</button><button data-acao="ponto"><kbd>T</kbd>o ponto todo</button></div>
    <button class="gravar${gravando}" data-acao="gravar" aria-label="gravar"><b></b></button>
    <div class="dir"><button data-acao="voce"${semVoce}><kbd>V</kbd>você</button><button data-acao="dois"${semVoce}><kbd>D</kbd>os dois</button>
      <span class="feitas">${feitas}</span></div>`;
}

export function pintar(raiz, ctx) {
  const { cena, ponto } = ctx.frase;
  raiz.innerHTML = `<div class="c">
    <header><span class="onde"><b>${cena.cena}</b>${esc(cena.titulo)}<i>›</i>${esc(ponto.titulo)}</span><nav class="trilha">${trilha(ctx)}</nav>
      <span class="setas"><button data-acao="anterior">↑</button><button data-acao="proxima">↓</button></span></header>
    ${dicas(ponto)}
    <section class="cena"><svg class="rolo" height="${ALTURA}"></svg>
      <p class="linha" data-linha>${ctx.palavras.map(p => palavra(p, ctx)).join(' ')}</p><div class="ouvido"></div>
      <p class="situacao">${situacao(ctx, SITUACAO)}</p></section>
    <section class="comandos">${comandos(ctx)}</section>
    <section class="leitura${ctx.tentativa ? '' : ' so-modelo'}">${leitura(ctx)}</section>
  </div>`;
  desenhar(raiz, ctx);
}

const media = valores => valores.reduce((soma, v) => soma + v, 0) / valores.length;

function nota(caixa, curva, y) {
  const medidos = (curva ?? []).filter(st => st != null);
  if (!medidos.length) return '';
  const metade = Math.ceil(medidos.length / 2);
  const [de, ate] = [media(medidos.slice(0, metade)), media(medidos.slice(-metade))];
  return `${(caixa.x + caixa.w * 0.14).toFixed(1)},${y(de)} ${(caixa.x + caixa.w * 0.86).toFixed(1)},${y(ate)}`;
}

function rotulos(ctx, caixas) {
  return ctx.palavras.filter(p => rotulo(p)).map(p => (
    `<span class="${p.estado}" style="left:${caixas[p.i].x + caixas[p.i].w / 2}px">${esc(rotulo(p))}</span>`
  )).join('');
}

function desenhar(raiz, ctx) {
  const linha = raiz.querySelector('[data-linha]');
  const svg = raiz.querySelector('.rolo');
  ajustarLinha(linha, 52, 16);
  const largura = linha.clientWidth;
  const caixas = [];
  for (const el of linha.querySelectorAll('[data-i]')) caixas[Number(el.dataset.i)] = { x: el.offsetLeft, w: el.offsetWidth };
  const [baixo, alto] = limites([...ctx.palavras.map(p => p.modelo.curva), ...ctx.palavras.map(p => p.voce?.curva ?? null)], 1.5, 9);
  const y = st => (12 + (1 - (st - baixo) / (alto - baixo)) * (ALTURA - 24)).toFixed(1);
  svg.setAttribute('viewBox', `0 0 ${largura} ${ALTURA}`);
  svg.setAttribute('width', largura);
  const modelo = ctx.palavras.map(p => `<polyline class="m${p.forte ? ' forte' : ''}${p.dentro ? '' : ' fora'}" points="${nota(caixas[p.i], p.modelo.curva, y)}"/>`);
  const voce = ctx.palavras.filter(p => p.voce?.curva).map(p => `<polyline class="v${p.voce.forte ? ' forte' : ''}" points="${nota(caixas[p.i], p.voce.curva, y)}"/>`);
  svg.innerHTML = `<line class="zero" x1="0" x2="${largura}" y1="${y(0)}" y2="${y(0)}"/>${modelo.join('')}${voce.join('')}`;
  raiz.querySelector('.ouvido').innerHTML = rotulos(ctx, caixas);
}

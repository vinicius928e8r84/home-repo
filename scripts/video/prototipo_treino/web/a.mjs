import { NOTA, ajustarLinha, classes, esc, limites, melodia, rotulo, situacao, trilho } from './partes.mjs';

const { document } = globalThis;

export const nome = 'Pauta';
const ALTURA = 190;
const NS = 'http://www.w3.org/2000/svg';

function cenas(ctx) {
  return ctx.estado.dados.cenas.map(cena => {
    const ativa = cena === ctx.frase.cena ? ' class="ativa"' : '';
    return `<button${ativa} data-acao="frase" data-id="${cena.pontos[0].frases[0].id}"><i>${cena.cena}</i>${esc(cena.titulo)}</button>`;
  }).join('');
}

function pontos(ctx) {
  return ctx.frase.cena.pontos.map((ponto, i) => {
    const ativo = ponto === ctx.frase.ponto ? ' class="ativo"' : '';
    return `<li${ativo}><button data-acao="frase" data-id="${ponto.frases[0].id}"><i>${i + 1}</i>${esc(ponto.titulo)}</button></li>`;
  }).join('');
}

function frases(ctx) {
  return ctx.frase.ponto.frases.map((f, i) => {
    const classes = [f.id === ctx.frase.id ? 'ativa' : '', ctx.feitas.has(f.id) ? 'feita' : ''].join(' ');
    return `<button class="${classes}" data-acao="frase" data-id="${f.id}" title="${esc(f.texto)}">${i + 1}</button>`;
  }).join('');
}

function palavra(p, ctx) {
  const nomes = classes({ p: true, forte: p.forte, fora: !p.dentro, 'no-trecho': !ctx.inteira && p.dentro, [p.estado]: p.estado });
  const marca = classes({ pausa: true, 'so-sua': !p.pausa, sua: p.pausaSua });
  const pausa = p.pausa || p.pausaSua ? `<i class="${marca}"></i>` : '';
  return `<span class="${nomes}" data-i="${p.i}">${esc(p.t)}</span>${pausa}`;
}

const SITUACAO = {
  gravando: '<b class="rec"></b>gravando <span data-relogio></span> · espaço para parar',
  medindo: s => `<b class="gira"></b>o Whisper está ouvindo <span data-relogio></span>${s ? ` · costuma levar ${s} s` : ''}`,
  trecho: 'só este trecho · <button data-acao="limpar">voltar à frase inteira (esc)</button>',
  livre: 'clique numa palavra, ou arraste por até três, para treinar só o trecho',
};

function comandos(ctx) {
  const gravando = Boolean(ctx.estado.gravando);
  const semVoce = ctx.tentativa ? '' : ' disabled';
  return `<button class="lado" data-acao="anterior" aria-label="frase anterior">↑</button>
    <button class="acao" data-acao="modelo"><span>Ouvir o modelo</span><kbd>enter</kbd></button>
    <button class="gravar${gravando ? ' ligado' : ''}" data-acao="gravar" aria-label="${gravando ? 'parar' : 'gravar'}"><b></b><kbd>espaço</kbd></button>
    <button class="acao" data-acao="voce"${semVoce}><span>Ouvir você</span><kbd>V</kbd></button>
    <button class="acao" data-acao="dois"${semVoce}><span>Os dois</span><kbd>D</kbd></button>
    <button class="lado" data-acao="proxima" aria-label="próxima frase">↓</button>`;
}

function linhaDaLeitura(l) {
  const nota = l.nota === null ? '' : ` ${NOTA[l.nota]}`;
  return `<tr class="${nota}"><th>${l.nome}</th>
    <td class="voce">${l.voce ?? '<s>—</s>'}</td><td class="modelo">${l.modelo ?? ''}</td>
    <td class="unidade">${l.unidade}</td><td class="como">${l.como}</td></tr>`;
}

function leitura(ctx) {
  const cabeca = ctx.tentativa ? 'você' : '';
  return `<table><thead><tr><th></th><td class="voce">${cabeca}</td><td class="modelo">modelo</td><td></td><td class="como">como foi medido</td></tr></thead>
    <tbody>${ctx.leitura.map(linhaDaLeitura).join('')}</tbody></table>`;
}

function tentativas(ctx) {
  if (!ctx.daFaixa.length) return '';
  const botoes = ctx.daFaixa.map((t, i) => {
    const ativa = t === ctx.tentativa ? ' class="ativa"' : '';
    return `<button${ativa} data-acao="tentativa" data-id="${t.id}" title="${esc(t.ouvido)}">${i + 1}</button>`;
  }).join('');
  return `<span>tentativas</span>${botoes}`;
}

function dicas(ctx) {
  const ponto = ctx.frase.ponto;
  const itens = ponto.dicas.slice(0, 5).map(d => `<li><b>${esc(d.word)}</b><span>${esc(d.respell)}</span></li>`).join('');
  const reserva = ponto.reserva ? `<p class="reserva">${esc(ponto.reserva)}</p>` : '';
  return `<p class="ideia">${esc(ponto.ideia)}</p>${reserva}<ul>${itens}</ul>`;
}

export function pintar(raiz, ctx) {
  const ordem = ctx.frase.ponto.frases.findIndex(f => f.id === ctx.frase.id) + 1;
  raiz.innerHTML = `<div class="a">
    <header class="topo"><strong>Treino de fala</strong><nav class="cenas">${cenas(ctx)}</nav><em>parte 2 · cenas que faltam</em></header>
    <ol class="pontos">${pontos(ctx)}</ol>
    <section class="pauta">
      <div class="rotulo"><span>frase ${ordem} de ${ctx.frase.ponto.frases.length}</span><span class="frases">${frases(ctx)}</span>
        <span class="tentativas">${tentativas(ctx)}</span></div>
      <div class="quadro"><svg class="curvas" height="${ALTURA}"></svg><p class="linha" data-linha>${ctx.palavras.map(p => palavra(p, ctx)).join(' ')}</p>
        <div class="ouvido"></div></div>
      <div class="legenda"><span class="m">modelo</span><span class="v">você</span><span class="f">palavra forte</span><span class="s">você deu força</span><span class="r">respiro</span>
        <span class="z">a linha do meio é o tom médio de cada voz</span></div>
      <p class="situacao">${situacao(ctx, SITUACAO)}</p>
    </section>
    <section class="comandos">${comandos(ctx)}</section>
    <section class="leitura">${leitura(ctx)}</section>
    <aside class="apoio">${dicas(ctx)}</aside>
  </div>`;
  desenhar(raiz, ctx);
}

function caixasDe(linha) {
  const caixas = [];
  for (const el of linha.querySelectorAll('[data-i]')) caixas[Number(el.dataset.i)] = { x: el.offsetLeft, w: el.offsetWidth };
  return caixas;
}

function traco(svg, classe, d) {
  const el = document.createElementNS(NS, 'path');
  el.setAttribute('class', classe);
  el.setAttribute('d', d);
  svg.append(el);
}

function previa(ctx, caixas, y) {
  const pontosDaVoz = ctx.pendente?.previa?.pontos ?? [];
  if (pontosDaVoz.length < 2) return '';
  const [a, b] = [caixas[ctx.faixa.de], caixas[ctx.faixa.ate - 1]];
  const [t0, t1] = [pontosDaVoz[0][0], pontosDaVoz.at(-1)[0]];
  const x = t => a.x + ((t - t0) / (t1 - t0 || 1)) * (b.x + b.w - a.x);
  return pontosDaVoz.map(([t, st], i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)} ${y(st).toFixed(1)}`).join(' ');
}

function ouvidos(ctx, caixas) {
  const grupos = [];
  for (const p of ctx.palavras.filter(q => q.voce && q.estado !== 'clara')) {
    const texto = rotulo(p);
    const ultimo = grupos.at(-1);
    if (ultimo && ultimo.texto === texto && ultimo.ate === p.i - 1) ultimo.ate = p.i;
    else grupos.push({ texto, estado: p.estado, de: p.i, ate: p.i });
  }
  return grupos.map(g => {
    const meio = (caixas[g.de].x + caixas[g.ate].x + caixas[g.ate].w) / 2;
    return `<span class="${g.estado}" style="left:${meio}px">${esc(g.texto)}</span>`;
  });
}

function desenhar(raiz, ctx) {
  const linha = raiz.querySelector('[data-linha]');
  const svg = raiz.querySelector('.curvas');
  ajustarLinha(linha, 44, 15);
  const caixas = caixasDe(linha);
  const largura = linha.clientWidth;
  svg.setAttribute('viewBox', `0 0 ${largura} ${ALTURA}`);
  svg.setAttribute('width', largura);
  const doModelo = ctx.frase.contorno;
  const seus = ctx.tentativa?.contorno.pontos ?? [];
  const [baixo, alto] = limites([doModelo.map(p => p[1]), seus.map(p => p[1])]);
  const y = st => 14 + (1 - (Math.min(alto, Math.max(baixo, st)) - baixo) / (alto - baixo)) * (ALTURA - 34);
  traco(svg, 'meio', `M0 ${y(0)} H${largura}`);
  const xModelo = trilho(ctx.palavras.map(p => ({ i: p.i, inicio: p.modelo.inicio, fim: p.modelo.fim })), caixas);
  const xSeu = trilho(ctx.palavras.filter(p => p.voce).map(p => ({ i: p.i, inicio: p.voce.inicio, fim: p.voce.fim })), caixas);
  for (const d of melodia(doModelo, xModelo, y)) traco(svg, 'modelo', d);
  for (const d of melodia(seus, xSeu, y)) traco(svg, 'voce', d);
  traco(svg, 'previa', previa(ctx, caixas, y));
  ctx.palavras.filter(p => p.forte).forEach(p => marca(svg, 'forte', caixas[p.i], ALTURA - 7));
  ctx.palavras.filter(p => p.forte && p.voce?.forte).forEach(p => marca(svg, 'forte sua', caixas[p.i], ALTURA - 7));
  raiz.querySelector('.ouvido').innerHTML = ouvidos(ctx, caixas).join('');
}

function marca(svg, classe, caixa, y) {
  const el = document.createElementNS(NS, 'circle');
  el.setAttribute('class', classe);
  el.setAttribute('cx', caixa.x + caixa.w / 2);
  el.setAttribute('cy', y);
  el.setAttribute('r', classe.includes('sua') ? 6.5 : 3);
  svg.append(el);
}

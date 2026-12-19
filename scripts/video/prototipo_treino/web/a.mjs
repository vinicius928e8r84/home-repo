import { GRAU, maiores, marcasDe } from './marcas.mjs';
import { ajustarLinha, classes, esc, limites, melodia, rotulo, situacao, trilho } from './partes.mjs';
import { tabela } from './tabela.mjs';

const { document } = globalThis;

export const nome = 'Pauta';
const NS = 'http://www.w3.org/2000/svg';
const MEDIDAS = { frase: { altura: 190, letra: 44 }, ponto: { altura: 112, letra: 31 } };
const LARGURA_DA_LETRA = 6.3;
const QUEM = { modelo: 'soando', voce: 'soando-voce' };
const trilhos = new Map();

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

function escopos(ctx) {
  const frases = ctx.frase.ponto.frases;
  const inteiro = `<button class="${classes({ inteiro: true, ativa: ctx.emPonto })}" data-acao="escopo" data-escopo="ponto"
    title="ouvir e gravar as ${frases.length} frases de uma vez (T)">ponto inteiro</button>`;
  return inteiro + frases.map((f, i) => {
    const nomes = classes({ ativa: !ctx.emPonto && f.id === ctx.frase.id, feita: ctx.feitas.has(f.id) });
    return `<button class="${nomes}" data-acao="escolher" data-id="${f.id}" title="${esc(f.texto)}">${i + 1}</button>`;
  }).join('');
}

function palavra(p, linha) {
  const nomes = classes({ p: true, forte: p.forte, fora: !p.dentro, 'no-trecho': linha.trecho && p.dentro, [p.estado]: p.estado });
  const marca = classes({ pausa: true, 'so-sua': !p.pausa, sua: p.pausaSua });
  const pausa = p.pausa || p.pausaSua ? `<i class="${marca}"></i>` : '';
  return `<span class="${nomes}" data-i="${p.i}">${esc(p.t)}</span>${pausa}`;
}

const origem = tentativa => (tentativa?.recorte ? ` · a sua voz é o recorte da gravação ${tentativa.doPonto ? 'do ponto' : 'da frase'}` : '');

const SITUACAO = {
  gravando: '<b class="rec"></b>gravando <span data-relogio></span> · espaço para parar',
  medindo: s => `<b class="gira"></b>o Whisper está ouvindo <span data-relogio></span>${s ? ` · costuma levar ${s} s` : ''}`,
  trecho: tentativa => `só este trecho${origem(tentativa)} · <button data-acao="limpar">voltar (esc)</button>`,
  ponto: n => `ponto inteiro: grave as ${n} frases de uma vez e as medidas saem por frase · clique numa palavra para o trecho, num número para a frase`,
  livre: 'clique numa palavra, ou arraste por até três, para treinar só o trecho · T mostra o ponto inteiro',
};

function comandos(ctx) {
  const gravando = Boolean(ctx.estado.gravando);
  const semVoce = ctx.temVoz ? '' : ' disabled';
  return `<button class="lado" data-acao="anterior" aria-label="${ctx.emPonto ? 'ponto anterior' : 'frase anterior'}">↑</button>
    <button class="acao" data-acao="modelo"><span>Ouvir o modelo</span><kbd>enter</kbd></button>
    <button class="gravar${gravando ? ' ligado' : ''}" data-acao="gravar" aria-label="${gravando ? 'parar' : 'gravar'}"><b></b><kbd>espaço</kbd></button>
    <button class="acao" data-acao="voce"${semVoce}><span>Ouvir você</span><kbd>V</kbd></button>
    <button class="acao" data-acao="dois"${semVoce}><span>Um depois do outro</span><kbd>D</kbd></button>
    <button class="acao" data-acao="juntos"${semVoce}><span>Os dois juntos</span><kbd>S</kbd></button>
    <button class="lado" data-acao="proxima" aria-label="${ctx.emPonto ? 'próximo ponto' : 'próxima frase'}">↓</button>`;
}

function volume(canal, texto, valor) {
  const pct = Math.round(valor * 100);
  return `<label class="${canal}"><span>${texto}</span><input type="range" min="0" max="100" step="5" value="${pct}" data-volume="${canal}"
    aria-label="volume: ${texto}"><output>${pct}%</output></label>`;
}

function mistura(ctx) {
  const m = ctx.estado.mistura;
  return `<span class="titulo">nos dois juntos</span>${volume('modelo', 'modelo', m.modelo)}${volume('voce', 'você', m.voce)}
    <label class="ouvidos"><input type="checkbox" data-separar${m.separar ? ' checked' : ''}><span>um em cada ouvido</span>
    <small>modelo à esquerda, você à direita</small></label>
    <span class="alinha">as duas vozes saem alinhadas pelo começo da primeira palavra${ctx.pontoInteiro ? ' de cada frase' : ''}</span>`;
}

function tentativas(ctx) {
  if (!ctx.opcoes.length) return '';
  const botoes = ctx.opcoes.map((t, i) => {
    const nomes = classes({ ativa: t.ativa, 'do-ponto': t.doPonto && !ctx.pontoInteiro });
    const dica = t.doPonto && !ctx.pontoInteiro ? 'da gravação do ponto: ' : '';
    return `<button class="${nomes}" data-acao="tentativa" data-id="${t.id}" title="${dica}${esc(t.ouvido)}">${i + 1}</button>`;
  }).join('');
  return `<span>${ctx.pontoInteiro ? 'gravações do ponto' : 'tentativas'}</span>${botoes}`;
}

function dicas(ctx) {
  const ponto = ctx.frase.ponto;
  const itens = ponto.dicas.slice(0, 5).map(d => `<li><b>${esc(d.word)}</b><span>${esc(d.respell)}</span></li>`).join('');
  const reserva = ponto.reserva ? `<p class="reserva">${esc(ponto.reserva)}</p>` : '';
  return `<p class="ideia">${esc(ponto.ideia)}</p>${reserva}<ul>${itens}</ul>`;
}

function quadro(linha, n, ctx) {
  const medida = MEDIDAS[ctx.estado.escopo];
  const numero = ctx.emPonto
    ? `<button class="numero" data-acao="escolher" data-id="${linha.frase.id}" title="ficar só nesta frase">${n + 1}</button>` : '';
  const vazia = linha.tentativa ? '' : ' vazia';
  return `<div class="${classes({ quadro: true, ativa: ctx.emPonto && linha.ativa })}" data-frase="${linha.frase.id}">${numero}
    <svg class="curvas" height="${medida.altura}"></svg>
    <p class="linha" data-linha>${linha.palavras.map(p => palavra(p, linha)).join(' ')}</p>
    <div class="ouvido"></div><div class="onde${vazia}"><b>tom</b><b>força</b><b>duração</b></div>
    <i class="cursor modelo" hidden></i><i class="cursor voce" hidden></i></div>`;
}

function ondeMudaMais(ctx) {
  const { chips, menores } = maiores(ctx.linhas);
  if (!chips.length && !menores) return '';
  const botoes = chips.map(c => {
    const frase = ctx.linhas.length > 1 ? `<i>${c.n}</i>` : '';
    return `<button data-acao="palavra" data-id="${c.frase}" data-de="${c.i}" title="ouvir só esta palavra">${frase}<b>${esc(c.t)}</b>${esc(c.texto)}</button>`;
  }).join('');
  const resto = menores ? `<span>${chips.length ? 'e mais ' : ''}${menores} ${menores > 1 ? 'diferenças menores' : 'diferença menor'}, em âmbar</span>` : '';
  return `<span class="titulo">onde muda mais</span>${botoes}${resto}`;
}

export function pintar(raiz, ctx) {
  const total = ctx.frase.ponto.frases.length;
  const ordem = ctx.frase.ponto.frases.findIndex(f => f.id === ctx.frase.id) + 1;
  const onde = ctx.emPonto ? `ponto inteiro · ${total} frases` : `frase ${ordem} de ${total}`;
  raiz.innerHTML = `<div class="a ${ctx.estado.escopo}">
    <header class="topo"><strong>Treino de fala</strong><nav class="cenas">${cenas(ctx)}</nav><em>parte 2 · cenas que faltam</em></header>
    <ol class="pontos">${pontos(ctx)}</ol>
    <section class="pauta">
      <div class="rotulo"><span class="onde-estou">${onde}</span><span class="frases">${escopos(ctx)}</span><kbd>T</kbd>
        <span class="tentativas">${tentativas(ctx)}</span></div>
      ${ctx.linhas.map((linha, n) => quadro(linha, n, ctx)).join('')}
      <div class="legenda"><span class="m">modelo</span><span class="v">você</span><span class="f">palavra forte</span><span class="s">você deu força</span><span class="r">respiro</span>
        <span class="z">a linha do meio é o tom médio de cada voz</span></div>
      <div class="muda">${ondeMudaMais(ctx)}</div>
      <p class="situacao">${situacao(ctx, SITUACAO)}</p>
    </section>
    <section class="comandos">${comandos(ctx)}</section>
    <section class="mistura">${mistura(ctx)}</section>
    <section class="leitura">${tabela(ctx)}</section>
    <aside class="apoio">${dicas(ctx)}</aside>
  </div>`;
  trilhos.clear();
  for (const linha of ctx.linhas) desenhar(raiz.querySelector(`[data-frase="${linha.frase.id}"]`), linha, ctx);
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

function previa(linha, ctx, caixas, y) {
  const pontosDaVoz = (linha.ativa && !ctx.pontoInteiro && ctx.pendente?.previa?.pontos) || [];
  if (pontosDaVoz.length < 2) return '';
  const [a, b] = [caixas[linha.faixa.de], caixas[linha.faixa.ate - 1]];
  const [t0, t1] = [pontosDaVoz[0][0], pontosDaVoz.at(-1)[0]];
  const x = t => a.x + ((t - t0) / (t1 - t0 || 1)) * (b.x + b.w - a.x);
  return pontosDaVoz.map(([t, st], i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)} ${y(st).toFixed(1)}`).join(' ');
}

function ouvidos(linha, caixas) {
  const grupos = [];
  for (const p of linha.palavras.filter(q => q.voce && q.estado !== 'clara')) {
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

function ondeMuda(linha, caixas) {
  const fim = {};
  const pecas = [];
  for (const p of linha.palavras) {
    const meio = caixas[p.i].x + caixas[p.i].w / 2;
    for (const m of marcasDe(p)) {
      const metade = (m.curto.length * LARGURA_DA_LETRA) / 2;
      const cabe = meio - metade > (fim[m.tipo] ?? -Infinity) + 3;
      fim[m.tipo] = cabe ? meio + metade : Math.max(fim[m.tipo], meio + 4);
      pecas.push(`<span class="${classes({ [m.tipo]: true, [GRAU[m.grau]]: true, ponto: !cabe })}" data-diverge="${m.tipo}" data-de="${p.i}"
        data-tamanho="${esc(m.curto)}" style="left:${meio.toFixed(1)}px" title="${esc(`${p.t}: ${m.longo}`)}">${cabe ? esc(m.curto) : ''}</span>`);
    }
  }
  return pecas.join('');
}

function escala(linha, altura) {
  const curvas = [linha.frase.contorno, linha.tentativa?.contorno.pontos ?? []];
  const [baixo, alto] = limites(curvas.map(curva => curva.map(p => p[1])));
  return st => 14 + (1 - (Math.min(alto, Math.max(baixo, st)) - baixo) / (alto - baixo)) * (altura - 34);
}

function desenhar(quadroDaFrase, linha, ctx) {
  const medida = MEDIDAS[ctx.estado.escopo];
  const texto = quadroDaFrase.querySelector('[data-linha]');
  const svg = quadroDaFrase.querySelector('.curvas');
  ajustarLinha(texto, medida.letra, 15);
  const caixas = caixasDe(texto);
  const largura = texto.clientWidth;
  svg.setAttribute('viewBox', `0 0 ${largura} ${medida.altura}`);
  svg.setAttribute('width', largura);
  const y = escala(linha, medida.altura);
  traco(svg, 'meio', `M0 ${y(0)} H${largura}`);
  const xModelo = trilho(linha.palavras.map(p => ({ i: p.i, inicio: p.modelo.inicio, fim: p.modelo.fim })), caixas);
  const xSeu = trilho(linha.palavras.filter(p => p.voce).map(p => ({ i: p.i, inicio: p.voce.inicio, fim: p.voce.fim })), caixas);
  trilhos.set(linha.frase.id, { modelo: xModelo, voce: xSeu });
  for (const d of melodia(linha.frase.contorno, xModelo, y)) traco(svg, 'modelo', d);
  for (const d of melodia(linha.tentativa?.contorno.pontos ?? [], xSeu, y)) traco(svg, 'voce', d);
  traco(svg, 'previa', previa(linha, ctx, caixas, y));
  linha.palavras.filter(p => p.forte).forEach(p => marca(svg, 'forte', caixas[p.i], medida.altura - 7));
  linha.palavras.filter(p => p.forte && p.voce?.forte).forEach(p => marca(svg, 'forte sua', caixas[p.i], medida.altura - 7));
  quadroDaFrase.querySelector('.ouvido').innerHTML = ouvidos(linha, caixas).join('');
  quadroDaFrase.querySelector('.onde').insertAdjacentHTML('beforeend', ondeMuda(linha, caixas));
}

function marca(svg, classe, caixa, y) {
  const el = document.createElementNS(NS, 'circle');
  el.setAttribute('class', classe);
  el.setAttribute('cx', caixa.x + caixa.w / 2);
  el.setAttribute('cy', y);
  el.setAttribute('r', classe.includes('sua') ? 6.5 : 3);
  svg.append(el);
}

function andarCursor(quadroDaFrase, quem, cursor) {
  const x = cursor ? trilhos.get(quadroDaFrase.dataset.frase)?.[quem](cursor.t) ?? null : null;
  const el = quadroDaFrase.querySelector(`.cursor.${quem}`);
  el.hidden = x === null;
  if (x !== null) el.style.transform = `translateX(${x.toFixed(1)}px)`;
  for (const p of quadroDaFrase.querySelectorAll('[data-i]')) p.classList.toggle(QUEM[quem], Boolean(cursor) && Number(p.dataset.i) === cursor.i);
}

export function animar(raiz, cursores) {
  for (const quadroDaFrase of raiz.querySelectorAll('[data-frase]')) {
    const daqui = cursores.filter(c => c.frase === quadroDaFrase.dataset.frase);
    for (const quem of Object.keys(QUEM)) andarCursor(quadroDaFrase, quem, daqui.find(c => c.quem === quem));
    const soando = new Set(daqui.map(c => String(c.i)));
    for (const el of quadroDaFrase.querySelectorAll('[data-diverge]')) el.classList.toggle('agora', soando.has(el.dataset.de));
  }
}

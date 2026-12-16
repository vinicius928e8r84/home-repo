import { NOTA, ajustarLinha, classes, esc, limites, rotulo, situacao } from './partes.mjs';

export const nome = 'Estúdio';
const ALTURA = 120;
const COR = { verde: 'bom', amarela: 'perto', vermelha: 'longe' };

function lista(ctx) {
  const cor = new Map(ctx.estado.tentativas.filter(t => t.voce && t.ate - t.de === ctx.estado.porId.get(t.frase)?.palavras.length).map(t => [t.frase, COR[t.voce.cor] ?? '']));
  return ctx.estado.dados.cenas.map(cena => `<section><h2><i>${cena.cena}</i>${esc(cena.titulo)}</h2>${cena.pontos.map(ponto => `
    <h3>${esc(ponto.titulo)}</h3>${ponto.frases.map(f => {
    const classes = [f.id === ctx.frase.id ? 'ativa' : '', ctx.feitas.has(f.id) ? 'feita' : '', cor.get(f.id) ?? ''].join(' ');
    return `<button class="${classes}" data-acao="frase" data-id="${f.id}"><b></b><span>${esc(f.texto)}</span></button>`;
  }).join('')}`).join('')}</section>`).join('');
}

function coluna(p, ctx) {
  const nomes = classes({
    col: true, forte: p.forte, fora: !p.dentro, 'no-trecho': !ctx.inteira && p.dentro, [p.estado]: p.estado, respiro: p.pausa,
  });
  const certeza = p.voce?.certeza == null ? '<u class="vazio"></u>' : `<u style="--c:${p.voce.certeza}"></u>`;
  return `<span class="${nomes}" data-i="${p.i}"><em>${esc(p.t)}</em>${certeza}<small>${esc(rotulo(p))}</small></span>`;
}

const ULTIMAS = 5;
const SITUACAO = {
  gravando: '<b class="rec"></b>gravando <span data-relogio></span>',
  medindo: s => `<b class="gira"></b>Whisper ouvindo <span data-relogio></span>${s ? ` de ~${s} s` : ''}`,
  trecho: 'só este trecho · <button data-acao="limpar">frase inteira</button>',
  livre: 'clique numa palavra para treinar só o trecho',
};

function transporte(ctx) {
  const semVoce = ctx.tentativa ? '' : ' disabled';
  const gravando = ctx.estado.gravando ? ' ligado' : '';
  const numeradas = ctx.daFaixa.map((t, i) => ({ t, n: i + 1 })).slice(-ULTIMAS);
  const feitas = numeradas.map(({ t, n }) => `<button class="${t === ctx.tentativa ? 'ativa' : ''}" data-acao="tentativa" data-id="${t.id}">${n}</button>`).join('');
  return `<button class="gravar${gravando}" data-acao="gravar"><b></b><span>${gravando ? 'Parar' : 'Gravar'}</span><kbd>espaço</kbd></button>
    <button data-acao="modelo"><span>Modelo</span><kbd>enter</kbd></button>
    <button data-acao="voce"${semVoce}><span>Você</span><kbd>V</kbd></button>
    <button data-acao="dois"${semVoce}><span>Modelo → você</span><kbd>D</kbd></button>
    <div class="nivel"><i></i></div>
    <p class="situacao">${situacao(ctx, SITUACAO)}</p>
    <div class="feitas">${feitas}</div>`;
}

function regua(linha, escala, zonas) {
  const pct = v => Math.min(100, Math.max(0, ((v - escala[0]) / (escala[1] - escala[0])) * 100));
  const faixas = zonas.map(([de, ate, classe]) => `<i class="${classe}" style="left:${pct(de)}%;width:${pct(ate) - pct(de)}%"></i>`).join('');
  const numero = texto => (texto ? Number(texto.replace(',', '.')) : null);
  const [v, m] = [numero(linha.voce), numero(linha.modelo)];
  const modelo = m === null ? '' : `<b class="m" style="left:${pct(m)}%"></b>`;
  const voce = v === null ? '' : `<b class="v" style="left:${pct(v)}%"></b>`;
  return `<div class="regua">${faixas}${modelo}${voce}</div><div class="pontas"><span>${escala[0]}</span><span>${escala[1]}</span></div>`;
}

function desenhoDa(linha, ctx) {
  const { ritmo, faixa_de_tom: tom } = ctx.estado.dados.limiares;
  if (linha.chave === 'ppm') {
    return regua(linha, [90, 260], [[ritmo.amarelo_ppm[0], ritmo.amarelo_ppm[1], 'perto'], [ritmo.verde_ppm[0], ritmo.verde_ppm[1], 'bom']]);
  }
  if (linha.chave === 'tom_faixa_st') return regua(linha, [0, 18], [[tom.amarela_st, tom.verde_st, 'perto'], [tom.verde_st, 18, 'bom']]);
  if (linha.chave === 'forte') {
    return `<div class="fichas">${ctx.palavras.filter(p => p.forte && p.dentro).map(p => `<span class="${p.voce?.forte ? 'sim' : ''}">${esc(p.modelo.forma)}</span>`).join('')}</div>`;
  }
  if (linha.chave === 'pausas') {
    return `<div class="fichas">${ctx.palavras.filter(p => p.pausa && p.dentro && p.i < ctx.faixa.ate - 1).map(p => `<span class="${p.pausaSua ? 'sim' : ''}">${esc(p.modelo.forma)} ‖</span>`).join('')}</div>`;
  }
  return '';
}

function medidor(linha, ctx) {
  const nota = linha.nota === null ? '' : NOTA[linha.nota];
  const modelo = linha.modelo ? `<span class="m">${linha.modelo}</span>` : '';
  return `<article class="${nota}"><header><h4>${linha.nome}</h4><small>${linha.unidade}</small></header>
    <p class="valor"><span class="v">${linha.voce ?? '—'}</span>${modelo}</p>
    ${desenhoDa(linha, ctx)}<p class="como">${linha.como}</p></article>`;
}

export function pintar(raiz, ctx) {
  const rolagem = raiz.querySelector('.lista')?.scrollTop ?? 0;
  const { cena, ponto } = ctx.frase;
  raiz.innerHTML = `<div class="b">
    <aside class="lista"><h1>Treino de fala</h1>${lista(ctx)}</aside>
    <div class="mesa">
      <header><span>cena ${cena.cena}</span><b>${esc(ponto.titulo)}</b><p>${esc(ponto.ideia)}</p></header>
      <section class="palco-b">
        <div class="eixo"><span>mais agudo</span><span>tom médio</span><span>mais grave</span></div>
        <div class="faixa"><svg class="pontos" height="${ALTURA}"></svg><p class="linha" data-linha>${ctx.palavras.map(p => coluna(p, ctx)).join('')}</p></div>
        <div class="legenda"><span class="m">modelo</span><span class="v">você</span><span>cada ponto é o tom médio da palavra, em semitons acima ou abaixo do tom médio da voz (Praat)</span><span class="c">barra: certeza do Whisper na palavra</span></div>
      </section>
      <section class="transporte">${transporte(ctx)}</section>
      <section class="medidores">${ctx.leitura.map(l => medidor(l, ctx)).join('')}</section>
    </div></div>`;
  raiz.querySelector('.lista').scrollTop = rolagem;
  desenhar(raiz, ctx);
}

function bola(classe, x, cy, forte) {
  return cy == null ? '' : `<circle class="${classe}${forte ? ' forte' : ''}" cx="${x}" cy="${cy}" r="${forte ? 6 : 4}"/>`;
}

function haste(c, y, p) {
  const alturas = [p.modelo.tom_st, p.voce?.tom_st].map(st => (st == null ? null : y(st)));
  const x = (c.x + c.w / 2).toFixed(1);
  const liga = alturas.includes(null) ? '' : `<line class="liga" x1="${x}" x2="${x}" y1="${alturas[0]}" y2="${alturas[1]}"/>`;
  return `${liga}${bola('m', x, alturas[0], p.forte)}${bola('v', x, alturas[1], p.voce?.forte)}`;
}

function desenhar(raiz, ctx) {
  const linha = raiz.querySelector('[data-linha]');
  const svg = raiz.querySelector('.pontos');
  ajustarLinha(linha, 30, 12);
  const largura = linha.clientWidth;
  const caixas = [];
  for (const el of linha.querySelectorAll('[data-i]')) caixas[Number(el.dataset.i)] = { x: el.offsetLeft, w: el.offsetWidth };
  const [baixo, alto] = limites([ctx.palavras.map(p => p.modelo.tom_st), ctx.palavras.map(p => p.voce?.tom_st ?? null)], 1.5, 8);
  const y = st => (10 + (1 - (st - baixo) / (alto - baixo)) * (ALTURA - 20)).toFixed(1);
  svg.setAttribute('viewBox', `0 0 ${largura} ${ALTURA}`);
  svg.setAttribute('width', largura);
  const trilha = ctx.palavras.filter(p => p.modelo.tom_st != null).map(p => `${(caixas[p.i].x + caixas[p.i].w / 2).toFixed(1)},${y(p.modelo.tom_st)}`).join(' ');
  svg.innerHTML = `<line class="zero" x1="0" x2="${largura}" y1="${y(0)}" y2="${y(0)}"/><polyline class="trilha" points="${trilha}"/>
    ${ctx.palavras.map(p => haste(caixas[p.i], y, p)).join('')}`;
  raiz.querySelector('.eixo').style.setProperty('--zero', `${y(0)}px`);
  const ativa = raiz.querySelector('.lista .ativa');
  if (ativa && (ativa.offsetTop < raiz.querySelector('.lista').scrollTop || ativa.offsetTop > raiz.querySelector('.lista').scrollTop + 600)) ativa.scrollIntoView({ block: 'center' });
}

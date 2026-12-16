import path from 'node:path';
import process from 'node:process';

import { abrir, conferir, fechar, segundosDoWav } from './comum.mjs';

const [base = 'http://127.0.0.1:4396', gravacoes = ''] = process.argv.slice(2);
const TOLERANCIA_S = 0.5;
const SOM_MINIMO = 0.01;
const SILENCIO = 0.001;
const atrasos = [];

async function tocar(pagina, disparo) {
  const antes = await pagina.evaluate(() => {
    globalThis.picos = {};
    globalThis.visto = {};
    return globalThis.treino.som.toques.length;
  });
  await disparo();
  await pagina.waitForFunction(n => {
    const { toques } = globalThis.treino.som;
    return toques.length > n && toques.at(-1).terminou && !globalThis.treino.nucleo.estado.tocando;
  }, antes, { timeout: 90000 });
  return pagina.evaluate(n => ({ toques: globalThis.treino.som.toques.slice(n), picos: globalThis.picos, visto: globalThis.visto }), antes);
}

const noFim = (toque, alvo) => Math.abs(toque.ate - alvo.ate) < 0.001 || (toque.ate < alvo.ate && alvo.ate - toque.ate <= alvo.folga);
const oPedaco = (toque, alvo) => toque.url.endsWith(alvo.url) && toque.canal === alvo.canal && Math.abs(toque.de - alvo.de) < 0.001 && noFim(toque, alvo);
const ateOFim = toque => toque.terminou && Math.abs(toque.soou_s - (toque.ate - toque.de)) < TOLERANCIA_S;
const bate = (toque, alvo) => Boolean(toque) && oPedaco(toque, alvo) && ateOFim(toque);

function julgar(nome, { toques, picos, visto }, alvos, exatos = true) {
  const ultimos = toques.slice(-alvos.length);
  const certo = alvos.length > 0 && (!exatos || toques.length === alvos.length) && alvos.every((alvo, k) => bate(ultimos[k], alvo))
    && picos.saida > SOM_MINIMO;
  for (const toque of ultimos) atrasos.push(toque.durou_s - toque.soou_s);
  conferir(nome, certo, { toques, alvos, picos });
  return { toques: ultimos, picos, visto };
}

async function ouvir(pagina, nome, disparo, esperado) {
  const tocado = await tocar(pagina, disparo);
  return julgar(nome, tocado, Array.isArray(esperado) ? esperado : await pagina.evaluate(esperado));
}

const doModelo = () => {
  const { nucleo } = globalThis.treino;
  return nucleo.alvos().map(alvo => {
    const { de, ate } = nucleo.faixaDe(alvo);
    return { canal: 'modelo', url: alvo.audio, de: alvo.cortes[de], ate: alvo.cortes[ate], folga: 0, ancora: alvo.palavras[de].inicio };
  });
};

const daVoz = modo => {
  const { nucleo } = globalThis.treino;
  const FOLGA = { voz: 0.2, recorte: 0.1 };
  const gravada = nucleo.estado.tentativas.at(-1);
  const partes = gravada.frases ?? [{ ...gravada, inicio: gravada.contorno.inicio, fim: gravada.contorno.fim }];
  const ouvidas = partes.filter(parte => parte.inicio != null);
  const toque = (de, ate) => ({ canal: 'voce', url: gravada.arquivo, de, ate, folga: FOLGA.voz });
  const inteira = (parte, k) => toque(
    Math.max(ouvidas[k - 1]?.fim ?? 0, parte.inicio - FOLGA.voz), Math.min(ouvidas[k + 1]?.inicio ?? Infinity, parte.fim + FOLGA.voz),
  );
  const cada = ouvidas.map(inteira);
  if (modo === 'cada') return cada;
  if (modo === 'ponto') return [toque(cada[0].de, cada.at(-1).ate)];
  const k = ouvidas.findIndex(parte => parte.frase === nucleo.estado.atual);
  if (modo === 'frase') return [cada[k]];
  const { de, ate } = nucleo.faixa();
  const palavras = ouvidas[k].palavras.slice(de - ouvidas[k].de, ate - ouvidas[k].de).filter(p => p.inicio != null);
  return [toque(Math.max(0, palavras[0].inicio - FOLGA.recorte), palavras.at(-1).fim + FOLGA.recorte)];
};

const intercalar = (modelo, voz) => modelo.flatMap((alvo, k) => [alvo, voz[k]]);

function alinhados(toques, modelo) {
  const pares = [];
  for (let k = 0; k < toques.length; k += 2) pares.push([toques[k], toques[k + 1], modelo[k / 2]]);
  return pares.length > 0 && pares.every(([m, v, alvo]) => m.juntos && v?.juntos && Math.abs(m.ancora - alvo.ancora) < 0.001
    && Math.abs((m.comeco + m.ancora - m.de) - (v.comeco + v.ancora - v.de)) < 0.001);
}

async function juntos(pagina, nome, modo) {
  const modelo = await pagina.evaluate(doModelo);
  const alvos = intercalar(modelo, await pagina.evaluate(daVoz, modo));
  const { toques, picos, visto } = await ouvir(pagina, `${nome}: cada voz toca o seu pedaço`, () => pagina.keyboard.press('s'), alvos);
  conferir(`${nome}: as duas saem alinhadas pelo começo da primeira palavra`, alinhados(toques, modelo), toques);
  conferir(`${nome}: as duas vozes soam ao mesmo tempo`, picos.modelo > SOM_MINIMO && picos.voce > SOM_MINIMO, picos);
  const cursores = visto.cursorDoModelo > 0 && visto.cursorDaVoz > 0 && visto.palavraDoModelo > 0 && visto.palavraDaVoz > 0;
  conferir(`${nome}: um cursor de cada voz anda sobre a curva e sobre as palavras`, cursores, visto);
  return visto;
}

async function gravar(pagina, wav) {
  const antes = await pagina.evaluate(() => globalThis.treino.nucleo.estado.tentativas.length);
  await pagina.keyboard.press('Space');
  await pagina.waitForTimeout(Math.round(segundosDoWav(wav) * 1000) + 300);
  await pagina.keyboard.press('Space');
  await pagina.waitForFunction(n => {
    const { estado } = globalThis.treino.nucleo;
    return !estado.gravando && !estado.pendentes.length && (estado.tentativas.length > n || estado.aviso);
  }, antes, { timeout: 400000 });
  return pagina.evaluate(n => {
    const { estado } = globalThis.treino.nucleo;
    return estado.tentativas.length > n ? estado.tentativas.at(-1) : { falhou: estado.aviso };
  }, antes);
}

async function ajustar(pagina, modelo, voce, separar) {
  await pagina.evaluate(valores => {
    for (const canal of ['modelo', 'voce']) {
      const el = globalThis.document.querySelector(`[data-volume="${canal}"]`);
      el.value = String(valores[canal]);
      el.dispatchEvent(new globalThis.Event('input', { bubbles: true }));
    }
  }, { modelo, voce });
  await pagina.locator('[data-separar]').setChecked(separar);
}

async function arrastar(pagina, de, ate) {
  const caixa = i => pagina.locator(`[data-frase="c9-p1-f1"] [data-i="${i}"]`).boundingBox();
  const [a, b] = [await caixa(de), await caixa(ate)];
  await pagina.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
  await pagina.mouse.down();
  await pagina.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 6 });
  await pagina.mouse.up();
}

const onde = pagina => pagina.evaluate(() => {
  const { nucleo } = globalThis.treino;
  const { atual, escopo, selecao } = nucleo.estado;
  return { atual, escopo, selecao, cena: String(nucleo.frase().cena.cena), linhas: globalThis.document.querySelectorAll('[data-frase]').length };
});

async function mistura(pagina) {
  const s = () => pagina.keyboard.press('s');
  await ajustar(pagina, 0, 100, true);
  let { picos } = await tocar(pagina, s);
  const soEle = picos.modelo < SILENCIO && picos.voce > SOM_MINIMO && picos.esquerda < SILENCIO && picos.direita > SOM_MINIMO;
  conferir('modelo em zero e um em cada ouvido: só a voz dele soa, e só no ouvido direito', soEle, picos);
  await ajustar(pagina, 100, 0, true);
  ({ picos } = await tocar(pagina, s));
  const soModelo = picos.voce < SILENCIO && picos.modelo > SOM_MINIMO && picos.direita < SILENCIO && picos.esquerda > SOM_MINIMO;
  conferir('voz dele em zero e um em cada ouvido: só o modelo soa, e só no ouvido esquerdo', soModelo, picos);
  await ajustar(pagina, 100, 100, false);
  ({ picos } = await tocar(pagina, s));
  const todos = ['esquerda', 'direita', 'modelo', 'voce'].every(nome => picos[nome] > SOM_MINIMO);
  conferir('os dois em cheio e sem separar: as duas vozes saem nos dois ouvidos', todos, picos);
}

async function comAVozDele(pagina, wav) {
  const tecla = letra => () => pagina.keyboard.press(letra);
  const gravada = await gravar(pagina, wav);
  const partes = gravada.frases ?? [];
  conferir('gravou o ponto inteiro de uma vez e mediu', gravada.ponto === 'c9-p1' && partes.length === 2, gravada);
  const medidas = partes.every(p => p.inicio != null && p.voce && p.contorno.pontos.length > 0 && p.palavras.every(q => q.diverge));
  conferir('as medidas saem por frase dentro da gravação do ponto', partes.length === 2 && medidas, partes);
  conferir('a frase 2 começa depois da frase 1 na gravação', partes.length === 2 && partes[1].inicio > partes[0].fim, partes.map(p => [p.inicio, p.fim]));
  await ouvir(pagina, 'ponto inteiro na voz dele: a gravação de ponta a ponta', tecla('v'), await pagina.evaluate(daVoz, 'ponto'));
  const visto = await juntos(pagina, 'ponto inteiro sobreposto', 'cada');
  conferir('ponto inteiro sobreposto: a marca de divergência acende quando a palavra soa', visto.marcaAcesa > 0, visto);
  await pagina.locator('.numero[data-id="c9-p1-f1"]').click();
  conferir('o número da frase volta para a frase sozinha', (await onde(pagina)).escopo === 'frase', await onde(pagina));
  await ouvir(pagina, 'frase 1 sozinha na voz dele, recortada da gravação do ponto', tecla('v'), await pagina.evaluate(daVoz, 'frase'));
  const emSeguida = intercalar(await pagina.evaluate(doModelo), await pagina.evaluate(daVoz, 'frase'));
  await ouvir(pagina, 'frase 1: um depois do outro', tecla('d'), emSeguida);
  await juntos(pagina, 'frase 1 sobreposta', 'frase');
  await mistura(pagina);
  await ouvir(pagina, 'trecho de 3 palavras, arrastando', () => arrastar(pagina, 11, 13), doModelo);
  const trecho = await onde(pagina);
  conferir('a seleção ficou nas palavras 11 a 13', trecho.selecao?.de === 11 && trecho.selecao?.ate === 14, trecho);
  await ouvir(pagina, 'o mesmo trecho na voz dele, recortado da gravação do ponto', tecla('v'), await pagina.evaluate(daVoz, 'trecho'));
  await juntos(pagina, 'trecho sobreposto', 'trecho');
  await pagina.keyboard.press('Escape');
}

async function pontoInteiro(pagina, wav) {
  const enter = () => pagina.keyboard.press('Enter');
  await ouvir(pagina, 'frase 1 sozinha, página recém-aberta', enter, doModelo);
  await pagina.locator('[data-acao="escolher"][data-id="c9-p1-f2"]').first().click();
  await ouvir(pagina, 'frase 2 sozinha', enter, doModelo);
  await pagina.keyboard.press('t');
  const aberto = await onde(pagina);
  conferir('T abre o ponto inteiro com as duas frases na pauta', aberto.escopo === 'ponto' && aberto.linhas === 2, aberto);
  const doPonto = await ouvir(pagina, 'ponto inteiro no modelo: as duas frases em seguida', enter, doModelo);
  conferir('cada frase do ponto tocou do próprio arquivo', new Set(doPonto.toques.map(t => t.url)).size === 2, doPonto.toques);
  if (wav) await comAVozDele(pagina, wav);
  else await pagina.keyboard.press('t');
}

async function cenas(pagina) {
  const enter = () => pagina.keyboard.press('Enter');
  const cena = n => pagina.locator('.cenas button').nth(n).click();
  await cena(3);
  const doze = await onde(pagina);
  const titulo = await pagina.locator('.cenas .ativa').textContent();
  conferir('a cena 12 abre pela barra de cenas', doze.cena === '12' && titulo.includes('Recap'), { doze, titulo });
  await ouvir(pagina, 'cena 12, primeira frase sozinha', enter, doModelo);
  await pagina.keyboard.press('t');
  const ponto = await ouvir(pagina, 'cena 12, ponto inteiro no modelo', enter, doModelo);
  conferir('o primeiro ponto da cena 12 tocou as quatro frases', ponto.toques.length === 4, ponto.toques.map(t => t.url));
  await pagina.locator('.pontos button').nth(2).click();
  await ouvir(pagina, 'cena 12, último ponto (o que vem depois)', enter, doModelo);
  await pagina.keyboard.press('t');
  await cena(0);
  const volta = await onde(pagina);
  conferir('troca de cena e volta para a 9', volta.atual === 'c9-p1-f1' && volta.escopo === 'frase' && volta.cena === '9', volta);
  await ouvir(pagina, 'de volta à cena 9, a frase 1 toca sozinha', enter, doModelo);
  await pagina.keyboard.press('ArrowDown');
  await ouvir(pagina, 'segunda frase, pela seta', enter, doModelo);
  const seguidos = await tocar(pagina, async () => {
    await enter();
    await pagina.waitForTimeout(250);
    await enter();
    await pagina.waitForTimeout(250);
    await enter();
  });
  julgar('três toques seguidos, vale o último', seguidos, await pagina.evaluate(doModelo), false);
  await pagina.keyboard.press('ArrowDown');
  await ouvir(pagina, 'frase do ponto seguinte, pela seta', enter, doModelo);
}

async function fraseDaCena12(wav) {
  const { navegador, pagina } = await abrir(base, '/?f=c12-p1-f1', wav);
  const gravada = await gravar(pagina, wav);
  const medida = gravada.frase === 'c12-p1-f1' && Boolean(gravada.ouvido) && gravada.palavras.every(p => p.diverge);
  conferir('cena 12: gravou uma frase sozinha e mediu', medida, gravada);
  await ouvir(pagina, 'cena 12: a gravação da frase', () => pagina.keyboard.press('v'), await pagina.evaluate(daVoz, 'frase'));
  await juntos(pagina, 'cena 12: frase sobreposta', 'frase');
  await navegador.close();
}

async function soTrecho(wav) {
  const { navegador, pagina } = await abrir(base, '/?f=c9-p1-f1', wav);
  await ouvir(pagina, 'trecho antes de gravar', () => arrastar(pagina, 11, 13), doModelo);
  const gravada = await gravar(pagina, wav);
  const medida = gravada.frase === 'c9-p1-f1' && gravada.de === 11 && gravada.ate === 14 && Boolean(gravada.ouvido);
  conferir('gravou só o trecho e mediu', medida, gravada);
  await ouvir(pagina, 'a gravação do trecho', () => pagina.keyboard.press('v'), await pagina.evaluate(daVoz, 'frase'));
  await navegador.close();
}

const wav = nome => (gravacoes ? path.join(gravacoes, `${nome}.wav`) : '');
const { navegador, pagina } = await abrir(base, '/?f=c9-p1-f1', wav('ponto-c9-p1'));
await pontoInteiro(pagina, wav('ponto-c9-p1'));
await cenas(pagina);
await navegador.close();
if (gravacoes) {
  await fraseDaCena12(wav('frase-c12-p1-f1'));
  await soTrecho(wav('trecho'));
}
fechar(`relógio de parede menos relógio do áudio, pior caso: ${Math.max(...atrasos).toFixed(2)} s\n`);

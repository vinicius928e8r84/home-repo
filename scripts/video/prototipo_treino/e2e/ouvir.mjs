import { createRequire } from 'node:module';
import process from 'node:process';

const [base = 'http://127.0.0.1:4396', wav = ''] = process.argv.slice(2);
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE ?? 'playwright-core');
const TOLERANCIA_S = 0.5;
const atrasos = [];
const FLAGS = [
  '--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
  `--use-file-for-fake-audio-capture=${wav}%noloop`, '--autoplay-policy=no-user-gesture-required',
];
const falhas = [];
let feitos = 0;

function conferir(nome, certo, detalhe) {
  feitos += 1;
  if (!certo) falhas.push(`${nome}: ${JSON.stringify(detalhe)}`);
  process.stdout.write(`${certo ? 'ok  ' : 'FALHOU'} ${nome}\n`);
}

const ultimoToque = pagina => pagina.evaluate(() => {
  const { som } = globalThis.treino;
  return { total: som.toques.length, pico: globalThis.pico, ...som.toques.at(-1) };
});

async function esperarFim(pagina, antes) {
  await pagina.waitForFunction(n => {
    const { toques } = globalThis.treino.som;
    return toques.length > n && toques.at(-1).terminou && !globalThis.treino.nucleo.estado.tocando;
  }, antes, { timeout: 60000 });
}

async function ouvir(pagina, nome, disparo, esperado) {
  const antes = await pagina.evaluate(() => {
    globalThis.pico = 0;
    return globalThis.treino.som.toques.length;
  });
  await disparo();
  await esperarFim(pagina, antes);
  const toque = await ultimoToque(pagina);
  const alvo = await pagina.evaluate(esperado);
  const certo = toque.url.endsWith(alvo.url) && Math.abs(toque.de - alvo.de) < 0.001 && Math.abs(toque.ate - alvo.ate) < 0.001
    && Math.abs(toque.soou_s - (alvo.ate - alvo.de)) < TOLERANCIA_S && toque.pico > 0.01;
  atrasos.push(toque.durou_s - toque.soou_s);
  conferir(nome, certo, { toque, alvo });
}

const daFrase = () => {
  const { nucleo } = globalThis.treino;
  const frase = nucleo.frase();
  const { de, ate } = nucleo.faixa();
  return { url: frase.audio, de: frase.cortes[de], ate: frase.cortes[ate] };
};

const irPara = (pagina, id) => pagina.locator(`[data-acao="frase"][data-id="${id}"]`).first().click();

async function arrastar(pagina, de, ate) {
  const [a, b] = [await pagina.locator(`[data-i="${de}"]`).boundingBox(), await pagina.locator(`[data-i="${ate}"]`).boundingBox()];
  await pagina.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
  await pagina.mouse.down();
  await pagina.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 6 });
  await pagina.mouse.up();
}

async function gravar(pagina, variante) {
  const antes = await pagina.evaluate(() => globalThis.treino.nucleo.estado.tentativas.length);
  await pagina.keyboard.press('Space');
  await pagina.waitForTimeout(5200);
  await pagina.keyboard.press('Space');
  await pagina.waitForFunction(n => {
    const { estado } = globalThis.treino.nucleo;
    return estado.tentativas.length > n && !estado.pendentes.length;
  }, antes, { timeout: 300000 });
  const tentativa = await pagina.evaluate(() => globalThis.treino.nucleo.tentativaAtual());
  conferir(`${variante} gravou e mediu o trecho`, Boolean(tentativa?.ouvido), tentativa);
}

async function roteiro(pagina, v) {
  const enter = () => pagina.keyboard.press('Enter');
  await ouvir(pagina, `${v} primeira frase, página recém-aberta`, enter, daFrase);
  await irPara(pagina, 'c9-p1-f2');
  await ouvir(pagina, `${v} segunda frase do mesmo ponto`, enter, daFrase);
  await irPara(pagina, 'c9-p1-f1');
  await ouvir(pagina, `${v} volta para a primeira`, enter, daFrase);
  await ouvir(pagina, `${v} trecho de 3 palavras, arrastando`, () => arrastar(pagina, 11, 13), daFrase);
  const faixa = await pagina.evaluate(() => globalThis.treino.nucleo.faixa());
  conferir(`${v} a seleção ficou nas palavras 11 a 13`, faixa.de === 11 && faixa.ate === 14, faixa);
  if (wav) await gravar(pagina, v);
  await ouvir(pagina, `${v} o mesmo trecho depois de gravar`, enter, daFrase);
  if (wav) {
    await ouvir(pagina, `${v} a própria gravação`, () => pagina.keyboard.press('v'), () => {
      const t = globalThis.treino.nucleo.tentativaAtual();
      return { url: t.arquivo, de: Math.max(0, t.contorno.inicio - 0.2), ate: t.contorno.fim + 0.2 };
    });
  }
  await pagina.keyboard.press('Escape');
  await ouvir(pagina, `${v} frase inteira depois do trecho`, enter, daFrase);
  await irPara(pagina, 'c10-p1-f1');
  await ouvir(pagina, `${v} outra cena`, enter, daFrase);
  await irPara(pagina, 'c9-p1-f1');
  await pagina.keyboard.press('ArrowDown');
  await ouvir(pagina, `${v} de volta à cena 9, segunda frase`, enter, daFrase);
  await ouvir(pagina, `${v} três toques seguidos, vale o último`, async () => {
    await enter();
    await pagina.waitForTimeout(250);
    await enter();
    await pagina.waitForTimeout(250);
    await enter();
  }, daFrase);
  await pagina.keyboard.press('ArrowDown');
  await ouvir(pagina, `${v} frase do ponto seguinte, pela seta`, enter, daFrase);
}

async function rodar(navegador, variante) {
  const pagina = await navegador.newPage({ viewport: { width: 1440, height: 900 } });
  pagina.on('pageerror', erro => conferir(`${variante} sem erro na página`, false, erro.message));
  await pagina.goto(`${base}/?variant=${variante}`);
  await pagina.waitForFunction(() => globalThis.treino?.nucleo.estado.dados);
  await pagina.evaluate(() => {
    globalThis.pico = 0;
    setInterval(() => {
      globalThis.pico = Math.max(globalThis.pico, globalThis.treino.som.nivelDaSaida());
    }, 40);
  });
  await roteiro(pagina, variante);
  await pagina.close();
}

const navegador = await chromium.launch({ executablePath: process.env.CHROMIUM, headless: true, args: FLAGS });
for (const variante of ['a', 'b', 'c']) await rodar(navegador, variante);
await navegador.close();
process.stdout.write(`${feitos - falhas.length} de ${feitos} conferências passaram\n${falhas.join('\n')}\n`);
process.stdout.write(`relógio de parede menos relógio do áudio, pior caso: ${Math.max(...atrasos).toFixed(2)} s\n`);
process.exit(falhas.length ? 1 : 0);

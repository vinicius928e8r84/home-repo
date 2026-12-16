import fs from 'node:fs';
import { createRequire } from 'node:module';
import process from 'node:process';

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE ?? 'playwright-core');
const NIVEIS = ['saida', 'modelo', 'voce', 'esquerda', 'direita'];
const falhas = [];
let feitos = 0;

export function conferir(nome, certo, detalhe) {
  feitos += 1;
  if (!certo) falhas.push(`${nome}: ${JSON.stringify(detalhe)}`);
  process.stdout.write(`${certo ? 'ok  ' : 'FALHOU'} ${nome}\n`);
}

export function fechar(resumo = '') {
  process.stdout.write(`${feitos - falhas.length} de ${feitos} conferências passaram\n${falhas.join('\n')}\n${resumo}`);
  process.exit(falhas.length ? 1 : 0);
}

export function segundosDoWav(wav) {
  const cabeca = fs.readFileSync(wav).subarray(0, 44);
  return (fs.statSync(wav).size - 44) / cabeca.readUInt32LE(28);
}

function vigiar(niveis) {
  globalThis.picos = {};
  globalThis.visto = {};
  const contar = (nome, seletor) => {
    globalThis.visto[nome] = (globalThis.visto[nome] ?? 0) + (globalThis.document.querySelector(seletor) ? 1 : 0);
  };
  globalThis.setInterval(() => {
    for (const nome of niveis) globalThis.picos[nome] = Math.max(globalThis.picos[nome] ?? 0, globalThis.treino.som.nivel(nome));
    contar('cursorDoModelo', '.cursor.modelo:not([hidden])');
    contar('cursorDaVoz', '.cursor.voce:not([hidden])');
    contar('palavraDoModelo', '.p.soando');
    contar('palavraDaVoz', '.p.soando-voce');
    contar('marcaAcesa', '[data-diverge].agora');
  }, 30);
}

export async function abrir(base, caminho, wav = '', preparo = null) {
  const microfone = wav ? [`--use-file-for-fake-audio-capture=${wav}%noloop`] : [];
  const navegador = await chromium.launch({
    executablePath: process.env.CHROMIUM, headless: true,
    args: ['--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', ...microfone],
  });
  const pagina = await navegador.newPage({ viewport: { width: 1440, height: 900 } });
  pagina.on('pageerror', erro => conferir(`sem erro na página (${caminho})`, false, erro.message));
  if (preparo) await preparo(pagina);
  await pagina.goto(`${base}${caminho}`);
  await pagina.waitForFunction(() => globalThis.treino?.nucleo.estado.dados);
  await pagina.evaluate(vigiar, NIVEIS);
  return { navegador, pagina };
}

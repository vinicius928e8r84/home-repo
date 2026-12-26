import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(join(process.env.PLAYWRIGHT_EM ?? process.cwd(), 'x.js'))('playwright');
const pasta = process.env.PRINTS;
const LARGURAS = [[390, 844], [1280, 800]];
const PAGINAS = [
  { nome: 'indice', arquivo: './index.html', estados: [''] },
  { nome: 'a', arquivo: './a/index.html', estados: ['#oi', '#como', '#videos', '#seguir'] },
  { nome: 'b', arquivo: './b/index.html', estados: ['?de=youtube', '?de=x'] },
];
const CONTROLES = 'button:visible, a:visible, summary:visible';
const falhas = [];
let cliques = 0;

function exigir(condicao, texto) {
  if (!condicao) falhas.push(texto);
}

async function abrir(contexto, endereco, onde) {
  const pagina = await contexto.newPage();
  pagina.on('console', m => exigir(m.type() !== 'error', `${onde}: erro no console: ${m.text()}`));
  pagina.on('pageerror', e => exigir(false, `${onde}: erro no script: ${e.message}`));
  pagina.on('request', r => exigir(/^(file|data|about):/.test(r.url()), `${onde}: pediu rede: ${r.url()}`));
  await pagina.goto(endereco);
  return pagina;
}

async function semRolagemLateral(pagina, onde) {
  const [conteudo, janela] = await pagina.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  exigir(conteudo <= janela, `${onde}: rola para o lado (${conteudo} > ${janela})`);
}

const retrato = pagina => pagina.evaluate(() => `${location.href}|${scrollY}|${document.body.outerHTML}`);

async function clicarEmCada(contexto, endereco, onde) {
  const modelo = await abrir(contexto, endereco, onde);
  const total = await modelo.locator(CONTROLES).count();
  await modelo.close();
  exigir(total > 0, `${onde}: nenhum botão na tela`);
  for (let i = 0; i < total; i += 1) {
    const pagina = await abrir(contexto, endereco, onde);
    const alvo = pagina.locator(CONTROLES).nth(i);
    const nome = `${onde}, "${(await alvo.innerText()).trim().replace(/\s+/g, ' ').slice(0, 40)}"`;
    const jaAtivo = await alvo.evaluate(e => e.matches('[aria-pressed=true], [aria-current]'));
    const caixa = await alvo.boundingBox();
    exigir(caixa.height >= 44, `${nome}: alvo de toque com ${Math.round(caixa.height)}px de altura`);
    const antes = await retrato(pagina);
    await alvo.click({ timeout: 3000 }).catch(() => exigir(false, `${nome}: não dá para clicar`));
    await pagina.waitForTimeout(60);
    exigir(jaAtivo || antes !== await retrato(pagina), `${nome}: o clique não faz nada`);
    await semRolagemLateral(pagina, `${nome} depois do clique`);
    cliques += 1;
    await pagina.close();
  }
}

async function primeiraTela(pagina, onde) {
  const visivel = await pagina.evaluate(() => [...document.querySelectorAll('h1, h2, p, button, a')]
    .filter(e => e.checkVisibility() && e.getBoundingClientRect().bottom <= innerHeight)
    .map(e => e.innerText).join(' '));
  for (const parte of ['[nome]', 'PerpetualMiner', 'frases de séries e vídeos', 'cartões do Anki', 'vídeo', 'Seguir']) {
    exigir(visivel.includes(parte), `${onde}: falta "${parte}" na primeira tela`);
  }
}

async function honestidade(pagina, onde) {
  const texto = await pagina.evaluate(() => document.body.textContent);
  exigir(!/\d[\d.,]*\s*(mil\s*)?(seguidores|inscritos|visualizações)/i.test(texto), `${onde}: número de público inventado`);
  const semMarca = await pagina.locator('[data-inventado]').evaluateAll(
    itens => itens.filter(e => !/exemplo/i.test(e.textContent)).length);
  exigir(semMarca === 0, `${onde}: ${semMarca} itens inventados sem a marca de exemplo`);
}

async function fluxoA(contexto, base, onde) {
  const pagina = await abrir(contexto, `${base}#como`, onde);
  await pagina.getByRole('button', { name: 'harbor', exact: true }).click();
  exigir((await pagina.locator('#cartao').innerText()).includes('harbor'), `${onde}: o cartão não traz a palavra`);
  await pagina.getByRole('button', { name: 'Virar o cartão' }).click();
  exigir((await pagina.locator('#cartao').innerText()).includes('porto'), `${onde}: o verso não traz a tradução`);
  if (pasta) await pagina.waitForTimeout(700);
  if (pasta) await pagina.screenshot({ path: join(pasta, `${onde}-cartao.png`) });
  await pagina.close();
}

async function tocarSozinho(contexto, base, onde) {
  const pagina = await abrir(contexto, 'about:blank', onde);
  await pagina.clock.install();
  await pagina.goto(`${base}#oi`);
  const cena = () => pagina.evaluate(() => document.body.dataset.cena);
  await pagina.getByRole('button', { name: 'Tocar' }).click();
  await pagina.clock.runFor(7500);
  exigir(await cena() === 'como', `${onde}: tocar não passa para a parte seguinte`);
  await pagina.getByRole('button', { name: 'Pausar' }).click();
  await pagina.clock.runFor(30000);
  exigir(await cena() === 'como', `${onde}: pausar não segura a parte`);
  await pagina.close();
}

async function fluxoB(contexto, base, onde) {
  const pagina = await abrir(contexto, `${base}?de=x`, onde);
  exigir((await pagina.locator('#chegada').innerText()).includes('post'), `${onde}: quem vem do X não vê o post`);
  await pagina.getByRole('button', { name: 'Vídeos', exact: true }).click();
  exigir(await pagina.locator('[data-tipo=post]:visible').count() === 0, `${onde}: o filtro Vídeos mostra posts`);
  exigir(await pagina.locator('[data-tipo=video]:visible').count() > 0, `${onde}: o filtro Vídeos esconde vídeos`);
  await pagina.close();
}

async function conferirPagina(contexto, pagina, largura) {
  const base = new URL(pagina.arquivo, import.meta.url).href;
  for (const estado of pagina.estados) {
    const onde = `${pagina.nome}${estado.replace(/[^a-z]+/g, '-')}-${largura}`;
    const aberta = await abrir(contexto, base + estado, onde);
    await semRolagemLateral(aberta, onde);
    await honestidade(aberta, onde);
    if (pagina.nome !== 'indice' && estado === pagina.estados[0]) await primeiraTela(aberta, onde);
    if (pasta) await aberta.waitForTimeout(900);
    if (pasta) await aberta.screenshot({ path: join(pasta, `${onde}.png`), fullPage: pagina.nome === 'b' });
    await aberta.close();
    await clicarEmCada(contexto, base + estado, onde);
  }
  if (pagina.nome === 'a') await fluxoA(contexto, base, `a-${largura}`);
  if (pagina.nome === 'a') await tocarSozinho(contexto, base, `a-${largura}`);
  if (pagina.nome === 'b') await fluxoB(contexto, base, `b-${largura}`);
}

if (pasta) mkdirSync(pasta, { recursive: true });
const navegador = await chromium.launch();
for (const [width, height] of LARGURAS) {
  const contexto = await navegador.newContext({ viewport: { width, height }, hasTouch: width < 600 });
  for (const pagina of PAGINAS) {
    await conferirPagina(contexto, pagina, width).catch(e => exigir(false, `${pagina.nome}-${width}: ${e.message.split('\n')[0]}`));
  }
  await contexto.close();
}
await navegador.close();
process.stdout.write(falhas.length ? `${falhas.join('\n')}\n${falhas.length} falhas\n` : `tudo certo: ${cliques} cliques em ${fileURLToPath(new URL('.', import.meta.url))}\n`);
process.exitCode = falhas.length ? 1 : 0;

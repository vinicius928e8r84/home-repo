import process from 'node:process';

import { abrir, conferir, fechar } from './comum.mjs';

const [base = 'http://127.0.0.1:4396'] = process.argv.slice(2);
const GRAU = { 1: 'perto', 2: 'longe' };
const FORCA = { faltou: '○', a_mais: '●' };

const virgula = (valor, casas = 1) => valor.toFixed(casas).replace('.', ',');
const sinal = valor => (valor > 0 ? '+' : valor < 0 ? '−' : '') + virgula(Math.abs(valor));
const TAMANHO = {
  tom: m => sinal(m.d),
  duracao: m => `${virgula(m.vezes)}×`,
  forca: m => FORCA[m.tipo] + (m.d == null ? '' : sinal(m.d)),
};

const naPagina = () => {
  const { nucleo } = globalThis.treino;
  const { document } = globalThis;
  const medidas = [];
  for (const alvo of nucleo.linhas()) {
    const leitura = nucleo.leituraDe(alvo);
    (leitura?.palavras ?? []).forEach((palavra, k) => {
      for (const [tipo, medida] of Object.entries(palavra.diverge ?? {})) medidas.push({ frase: alvo.id, i: leitura.de + k, tipo, medida });
    });
  }
  const desenhadas = [...document.querySelectorAll('[data-diverge]')].map(el => ({
    frase: el.closest('[data-frase]').dataset.frase, i: Number(el.dataset.de), tipo: el.dataset.diverge, tamanho: el.dataset.tamanho,
    classes: [...el.classList], dica: el.title,
  }));
  const como = {};
  for (const tipo of ['tom', 'forca', 'duracao']) como[tipo] = document.querySelector(`[data-medida="onde-${tipo}"] .como`)?.textContent ?? '';
  return { medidas, desenhadas, como, chips: document.querySelectorAll('.muda button').length, limiares: nucleo.estado.dados.limiares };
};

function desenhada(esperada, desenhadas) {
  const marca = desenhadas.find(d => d.frase === esperada.frase && d.i === esperada.i && d.tipo === esperada.tipo);
  return Boolean(marca) && marca.tamanho === TAMANHO[esperada.tipo](esperada.medida) && marca.classes.includes(GRAU[esperada.medida.grau])
    && marca.dica.length > 0;
}

function conferencias({ medidas, desenhadas, como, chips, limiares }) {
  const longe = new Set(medidas.filter(m => m.medida.grau === 2).map(m => `${m.frase}/${m.i}`));
  const { faixa_de_tom: tom, pausas } = limiares;
  return [
    ['a gravação chega com divergências medidas, palavra por palavra', medidas.length > 0, medidas.length],
    ['cada divergência vira uma marca na palavra, com o tamanho da diferença e a cor do grau',
      medidas.length > 0 && medidas.every(m => desenhada(m, desenhadas)), medidas.filter(m => !desenhada(m, desenhadas))],
    ['não há marca sem medida', desenhadas.length === medidas.length, [desenhadas.length, medidas.length]],
    ['as três medidas aparecem: tom, força e duração', ['tom', 'forca', 'duracao'].every(t => como[t].length > 0), como],
    ['a lista de onde muda mais traz as palavras com diferença grande', chips === longe.size && chips > 0, [chips, longe.size]],
    ['a tabela diz os limiares do repo que marcam o tom', como.tom.includes(virgula(tom.amarela_st)) && como.tom.includes(virgula(tom.verde_st)), como.tom],
    ['a tabela diz os limiares do repo que marcam a duração',
      como.duracao.includes(virgula(pausas.entre_blocos_s, 2)) && como.duracao.includes(virgula(pausas.dentro_do_bloco_s, 2)), como.duracao],
  ];
}

async function semAMedida(pagina) {
  await pagina.route('**/api/tentativas', async rota => {
    const tentativas = await (await rota.fetch()).json();
    for (const tentativa of tentativas) {
      for (const parte of tentativa.frases ?? [tentativa]) parte.palavras.forEach(palavra => delete palavra.diverge);
    }
    await rota.fulfill({ json: tentativas });
  });
}

async function semODesenho(pagina) {
  await pagina.route('**/web/marcas.mjs', async rota => {
    const resposta = await rota.fetch();
    const original = await resposta.text();
    const mutado = original.replace('TIPOS.filter(tipo => diverge[tipo])', 'TIPOS.filter(() => false)');
    if (mutado === original) throw new Error('o mutante não achou o trecho do marcador em marcas.mjs');
    await rota.fulfill({ response: resposta, body: mutado });
  });
}

const MUTANTES = [
  ['o servidor deixa de anexar a divergência', semAMedida],
  ['a página deixa de desenhar a marca', semODesenho],
];

async function alvo() {
  const tentativas = await (await fetch(`${base}/api/tentativas`)).json();
  const doPonto = tentativas.findLast(t => t.frases);
  if (doPonto) return `/?f=${doPonto.frases[0].frase}&e=ponto`;
  const daFrase = tentativas.findLast(t => t.frase);
  if (!daFrase) throw new Error('não há tentativa gravada para conferir as marcas');
  return `/?f=${daFrase.frase}&e=frase`;
}

async function medir(caminho, preparo = null) {
  const { navegador, pagina } = await abrir(base, caminho, '', preparo);
  await pagina.waitForSelector('[data-frase] .onde');
  const lido = await pagina.evaluate(naPagina);
  await navegador.close();
  return conferencias(lido);
}

const caminho = await alvo();
for (const [nome, certo, detalhe] of await medir(caminho)) conferir(nome, certo, detalhe);
for (const [nome, preparo] of MUTANTES) {
  const reprovadas = (await medir(caminho, preparo)).filter(([, certo]) => !certo).map(([conferencia]) => conferencia);
  conferir(`mutante (${nome}): as conferências reprovam`, reprovadas.length > 0, reprovadas);
  process.stdout.write(`     reprovou em: ${reprovadas.join(' | ')}\n`);
}
fechar();
